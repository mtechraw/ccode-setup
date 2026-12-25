#!/usr/bin/env python3
"""Installs the engineering-mentor for Codex: skill, global rules and gate hook. Safe to re-run.

  ~/.agents/skills/engineering-mentor   the skill (an older copy is moved to ~/.local/share/letscode-cli/backups/ first)
  ~/.codex/hooks/engineering-mentor/    mentor-gate.py and the rules text, copied (stable paths, so hook trust survives updates)
  ~/.codex/hooks.json                   SessionStart (rules), UserPromptSubmit and PreToolUse (gate); other hooks are kept

Codex runs a new or changed hook only after you trust it once: start Codex and type /hooks.
Usage: install-codex-mentor.py <repo plugins/engineering-mentor dir>
"""
import filecmp
import json
import os
import shutil
import sys
import time
import tempfile
from pathlib import Path

HOME = os.path.expanduser("~")
CODEX_HOME = os.environ.get("CODEX_HOME") or os.path.join(HOME, ".codex")
SKILL_DST = os.path.join(HOME, ".agents", "skills", "engineering-mentor")
HOOK_DIR = os.path.join(CODEX_HOME, "hooks", "engineering-mentor")
HOOKS_JSON = os.path.join(CODEX_HOME, "hooks.json")
BACKUPS = os.path.join(HOME, ".local", "share", "letscode-cli", "backups")
MARK = "hooks/engineering-mentor/"  # identifies our entries in hooks.json


def same_tree(a, b):
    cmp = filecmp.dircmp(a, b, ignore=["__pycache__"])
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        return False
    return all(same_tree(os.path.join(a, d), os.path.join(b, d)) for d in cmp.common_dirs)


def install_skill(src):
    if os.path.isdir(SKILL_DST) and not os.path.islink(SKILL_DST) and same_tree(src, SKILL_DST):
        return "skill already up to date"
    note = ""
    if os.path.lexists(SKILL_DST):
        os.makedirs(BACKUPS, exist_ok=True)
        backup = os.path.join(BACKUPS, f"engineering-mentor-skill-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.move(SKILL_DST, backup)  # outside ~/.agents/skills, so Codex doesn't see two skills
        note = f" (previous copy moved to {backup})"
    os.makedirs(os.path.dirname(SKILL_DST), exist_ok=True)
    shutil.copytree(src, SKILL_DST, ignore=shutil.ignore_patterns("__pycache__"))
    return f"skill installed to {SKILL_DST}{note}"


def install_hook_files(plugin_dir):
    os.makedirs(HOOK_DIR, exist_ok=True)
    for src in (os.path.join(plugin_dir, "hooks", "mentor-gate.py"),
                os.path.join(plugin_dir, "codex", "mentor-rules-codex.md")):
        shutil.copy(src, os.path.join(HOOK_DIR, os.path.basename(src)))
    return f"gate and rules copied to {HOOK_DIR}"


def our_entries():
    gate = os.path.join(HOOK_DIR, "mentor-gate.py")
    rules = os.path.join(HOOK_DIR, "mentor-rules-codex.md")
    state = os.path.join(CODEX_HOME, "mentor-state", "sessions")
    run_gate = (f'command -v python3 >/dev/null 2>&1 || exit 0; '
                f'MENTOR_CLIENT=codex MENTOR_STATE_DIR="{state}" python3 -I "{gate}"')
    return {
        "SessionStart": {"matcher": "startup|resume|clear|compact",
                         "hooks": [{"type": "command", "command": f'cat "{rules}"'}]},
        "UserPromptSubmit": {"hooks": [{"type": "command", "command": run_gate}]},
        "PreToolUse": {"matcher": ".*", "hooks": [{"type": "command", "command": run_gate}]},
    }


def private_write(target, data):
    with tempfile.NamedTemporaryFile(dir=CODEX_HOME, delete=False) as tmp:
        tmp.write(data)
    try:
        os.replace(tmp.name, target)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def install_hooks_json():
    config = {}
    if os.path.exists(HOOKS_JSON):
        with open(HOOKS_JSON) as f:
            config = json.load(f)  # a broken file stops the install rather than being overwritten
    hooks = config.setdefault("hooks", {})
    before = json.dumps(config, sort_keys=True)
    for event, entry in our_entries().items():
        groups = [g for g in hooks.get(event, []) if MARK not in json.dumps(g)]
        hooks[event] = groups + [entry]
    if json.dumps(config, sort_keys=True) == before:
        return f"{HOOKS_JSON} already has the mentor hooks"
    if os.path.exists(HOOKS_JSON):
        private_write(HOOKS_JSON + ".bak-letscode-cli", Path(HOOKS_JSON).read_bytes())
    private_write(HOOKS_JSON, (json.dumps(config, indent=2) + "\n").encode())
    return f"mentor hooks added to {HOOKS_JSON} (trust them once in Codex: /hooks)"


def main():
    plugin_dir = os.path.abspath(sys.argv[1])
    for message in (install_skill(os.path.join(plugin_dir, "skills", "engineering-mentor")),
                    install_hook_files(plugin_dir),
                    install_hooks_json()):
        print(message)


if __name__ == "__main__":
    main()
