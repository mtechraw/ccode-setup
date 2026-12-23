#!/usr/bin/env python3
"""engineering-mentor gate: the deterministic part of the mentor's implementation lock.

Registered for two hook events, in Claude Code and in Codex (MENTOR_CLIENT=codex; same JSON in and out):
  UserPromptSubmit  sees only what the developer typed, so the model, files and tool output can't forge it.
                    "/engineering-mentor ..."      starts a mentor task for this session: LOCKED
                    "$engineering-mentor" anywhere  the same, Codex only (it loads the skill wherever it's mentioned)
                    "/engineering-mentor off"      ends it (in Codex: "$engineering-mentor off")
                    "APPROVE IMPLEMENTATION"       (standalone) unlocks the active task
                    "LOCK IMPLEMENTATION"          (standalone) locks it again
  PreToolUse        while a mentor task is LOCKED, denies anything that can change files or state;
                    while it is active at all, denies changes to the gate itself and to Claude Code settings.

State: one file per session in ~/.claude/mentor-state/sessions/<session_id>.json (or $MENTOR_STATE_DIR).
No file means no mentor task: the gate stays out of the way. A file that can't be read means LOCKED.
In Codex it also fails closed: while LOCKED it denies tools it doesn't know, and any error during a mentor task denies.
"""
import json
import os
import re
import shlex
import sys
import time

STATE_DIR = os.environ.get("MENTOR_STATE_DIR") or os.path.expanduser("~/.claude/mentor-state/sessions")
HOME = os.path.expanduser("~")
CODEX = os.environ.get("MENTOR_CLIENT") == "codex"

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch"}
# Codex tools that can't change files or state. While LOCKED in Codex, any other non-MCP tool is denied.
CODEX_SAFE_TOOLS = {
    "update_plan", "view_image", "web_search", "request_user_input", "tool_search",
    "list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource",
}  # Subagent tools (collaborationspawn_agent, ...) are left out on purpose: blocked until approval.
ACTIVATE = re.compile(r"(?<![\w$-])\$engineering-mentor(?![\w-])")
LINKED_MENTION = re.compile(r"\[\$engineering-mentor\]\([^)]*\)")
READ_ONLY_COMMANDS = {
    "ls", "cat", "head", "tail", "grep", "rg", "wc", "pwd", "echo", "which", "file", "stat", "tree", "du",
    "df", "diff", "cmp", "cd", "nl", "sort", "uniq", "cut", "basename", "dirname", "realpath", "readlink", "env", "date",
}
READ_ONLY_GIT = {"log", "diff", "show", "status", "blame", "rev-parse", "ls-files", "shortlog", "describe", "grep"}
READ_ONLY_MCP_VERBS = re.compile(r"(^|_)(get|list|read|search|query|fetch|describe|view|find|lookup)(_|$)", re.I)
# Paths the model must never touch while a mentor task is active: the gate, its state, settings and the skill.
PROTECTED = [
    os.path.join(HOME, ".claude", "mentor-state"),
    os.path.join(HOME, ".claude", "settings.json"),
    os.path.join(HOME, ".claude", "settings.local.json"),
    os.path.join(HOME, ".claude", "hooks"),
    os.path.join(HOME, ".claude", "skills", "engineering-mentor"),
    os.path.join(HOME, ".claude", "plugins"),
    os.path.join(HOME, ".claude", "CLAUDE.md"),
    os.path.join(HOME, ".codex", "mentor-state"),
    os.path.join(HOME, ".codex", "config.toml"),
    os.path.join(HOME, ".codex", "hooks.json"),
    os.path.join(HOME, ".codex", "hooks"),
    os.path.join(HOME, ".codex", "AGENTS.md"),
    os.path.join(HOME, ".codex", "AGENTS.override.md"),
    os.path.join(HOME, ".agents", "skills", "engineering-mentor"),
    "mentor-gate",
    ".claude/settings",
    ".codex/hooks",
    ".codex/config.toml",
]


def state_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "unknown")
    return os.path.join(STATE_DIR, f"{safe}.json")


def load_state(session_id):
    """None when no mentor task is active; {'corrupt': True} when the file exists but can't be trusted."""
    path = state_path(session_id)
    if not os.path.exists(path):
        return None
    try:
        with open(path) as f:
            state = json.load(f)
        if state.get("session_id") != session_id or not isinstance(state.get("approved"), bool):
            return {"corrupt": True}
        return state
    except Exception:
        return {"corrupt": True}


def save_state(session_id, approved):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = state_path(session_id) + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"session_id": session_id, "approved": approved, "changed_at": time.time()}, f)
    os.replace(tmp, state_path(session_id))


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"engineering-mentor gate: {reason}",
    }}))
    sys.exit(0)


def touches_protected(text):
    expanded = text.replace("~", HOME).replace("$HOME", HOME)
    return any(p in expanded for p in PROTECTED)


def bash_is_read_only(command):
    """True only for commands built from known read-only programs, with no writes, substitutions or redirects."""
    if re.search(r"`|\$\(|<\(|>\(", command):
        return False
    cleaned = re.sub(r"\d?>\s*/dev/null", "", command)
    if ">" in cleaned:
        return False
    for segment in re.split(r"\|\||&&|[|;&\n]", cleaned):
        segment = segment.strip()
        if not segment:
            continue
        try:
            words = shlex.split(segment)
        except ValueError:
            return False
        name = words[0]
        if name == "git":
            rest = words[1:]
            while rest[:1] and rest[0] in ("-C", "-c", "--git-dir", "--work-tree"):
                rest = rest[2:]  # these options take a value; the subcommand comes after it
            sub = next((w for w in rest if not w.startswith("-")), "")
            if sub not in READ_ONLY_GIT or any(w.startswith("--output") or w == "-o" for w in words):
                return False
        elif name == "sed":
            if "-n" not in words or any(w.startswith("-i") for w in words):
                return False
        elif name == "find":
            if any(w in ("-delete", "-exec", "-execdir", "-ok", "-fprint", "-fls") for w in words):
                return False
        elif name not in READ_ONLY_COMMANDS:
            return False
    return True


def command_text(tool_input):
    """The shell or patch text of a call; Codex may send the command as an argv list."""
    command = tool_input.get("command", "") if isinstance(tool_input, dict) else ""
    if isinstance(command, list):
        command = shlex.join(str(c) for c in command)
    return command if isinstance(command, str) else json.dumps(command)


def on_prompt(event):
    prompt = (event.get("prompt") or "").strip()
    session_id = event.get("session_id")
    # Codex only: a $ mention, possibly sent as a markdown link to the skill, e.g. [$engineering-mentor](.../SKILL.md)
    mention = CODEX and ACTIVATE.search(prompt)
    plain = " ".join(LINKED_MENTION.sub("$engineering-mentor", prompt).split()) if CODEX else prompt
    if prompt == "/engineering-mentor off" or plain == "$engineering-mentor off":
        try:
            os.remove(state_path(session_id))
        except FileNotFoundError:
            pass
    elif prompt == "/engineering-mentor" or prompt.startswith("/engineering-mentor ") or mention:
        save_state(session_id, approved=False)
    elif prompt in ("APPROVE IMPLEMENTATION", "LOCK IMPLEMENTATION"):
        if load_state(session_id) is not None:
            save_state(session_id, approved=prompt == "APPROVE IMPLEMENTATION")


def on_tool(event):
    state = load_state(event.get("session_id"))
    if state is None:
        return  # no mentor task in this session
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}
    blob = json.dumps(tool_input)
    command = command_text(tool_input)

    if touches_protected(blob) and (tool in WRITE_TOOLS or tool == "Bash" or tool.startswith("mcp__") or CODEX):
        if tool != "Bash" or not bash_is_read_only(command):
            deny("the mentor's own gate, state, skill and settings can't be changed during a mentor task.")
    if state.get("corrupt"):
        locked = True
    else:
        locked = not state["approved"]
    if not locked:
        return
    why = "implementation is LOCKED (state unreadable, failing closed)." if state.get("corrupt") else \
        "implementation is LOCKED until the developer sends a standalone APPROVE IMPLEMENTATION."
    if tool in WRITE_TOOLS:
        deny(why)
    if tool == "Bash" and (not command.strip() or not bash_is_read_only(command)):
        deny(why + " Only read-only commands may run before approval.")
    if tool.startswith("mcp__"):
        if not READ_ONLY_MCP_VERBS.search(tool.split("__")[-1]):
            deny(why + " MCP tools that may change state are blocked.")
    elif CODEX and tool != "Bash" and tool not in CODEX_SAFE_TOOLS:
        deny(why + f" Unknown tool {tool!r} is blocked until approval.")


def main():
    event = json.load(sys.stdin)
    name = event.get("hook_event_name")
    if name == "UserPromptSubmit":
        on_prompt(event)
    elif name == "PreToolUse":
        try:
            on_tool(event)
        except SystemExit:
            raise
        except Exception as exc:
            # A crash would let the call through, so during a mentor task fail closed.
            if os.path.exists(state_path(event.get("session_id"))):
                deny(f"internal error ({type(exc).__name__}), failing closed.")


if __name__ == "__main__":
    main()
