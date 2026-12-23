# Enforcement: what is guaranteed, what is not

## Current status
The gate hook (`hooks/mentor-gate.py` in the engineering-mentor plugin, or the developer's own copy registered in `~/.claude/settings.json`) enforces the implementation lock for the tool calls it classifies. Whether it is active depends on the developer's setup: if the plugin is not installed and no copy is registered, every rule here is behavioural. When asked how the lock is enforced, say which layer applies and don't claim more than that.

## Layers
| Layer | Mechanism | Strength |
|---|---|---|
| Skill instructions | SKILL.md and references | Behavioural (the model can fail to follow them) |
| Global rules | Plugin SessionStart hook (`hooks/mentor-rules.md`) or a `~/.claude/CLAUDE.md` section | Behavioural; reloaded after compaction |
| Plan Mode | Native; blocks edits until the plan is approved | Not a security boundary. Leaving it never unlocks the mentor gate |
| Gate hook | UserPromptSubmit + PreToolUse (`mentor-gate.py`) | Deterministic for the tool calls it classifies; fails closed on bad state |
| Sandbox (optional) | OS-level restriction of Bash writes | Strongest available; configured separately |

## How the gate works
- **State:** `~/.claude/mentor-state/sessions/<session_id>.json`. Only the UserPromptSubmit hook writes it, and that event carries only what the developer typed. The model, files, tool output and subagents can't create it.
- **Developer's commands** (typed as a message on its own):
  - `/engineering-mentor …` starts a mentor task for this session, LOCKED. A new one always starts LOCKED.
  - `APPROVE IMPLEMENTATION` unlocks the active task.
  - `LOCK IMPLEMENTATION` locks it again (use at S10, or after a deviation).
  - `/engineering-mentor off` ends the task.
- **While LOCKED it denies:** Edit, Write, MultiEdit, NotebookEdit; Bash unless every part of the command is a known read-only program (`ls`, `cat`, `grep`, `git log/diff/show/status/blame`, `sed -n`, `find` without `-delete`/`-exec`, `cd` …) with no redirects, `$( )` or backticks; MCP tools whose name isn't a read verb (get, list, read, search, query, fetch, describe, view, find, lookup).
- **While active at all, even approved:** denies changes to the gate, its state, the skill, `~/.claude/plugins`, `~/.claude/settings*.json` and `~/.claude/CLAUDE.md`.
- **Fail closed:** a state file that can't be parsed or names another session means LOCKED. Approval never carries to another session or a new task.
- **Subagents:** their tool calls go through the same PreToolUse hook in the same session.

## What the gate can't check (the skill must)
- Whether S5 really passed. The gate trusts the developer's `APPROVE IMPLEMENTATION`; the skill must refuse to treat an early approval as valid and say so.
- Scope after approval: any file can be edited once unlocked. Keep to the approved files and ask the developer to type `LOCK IMPLEMENTATION` on a deviation.
- Commits, pushes and deploys after approval need separate authorisation; the gate allows them once unlocked.

## Residual bypasses (disclose them, never deny them)
- Bash classification is a heuristic allow-list; unknown programs are denied, but a listed program with an unusual flag could write.
- Commands the developer runs with `!`, `@file` mentions and skill-injected shell commands don't pass through PreToolUse.
- Starting Claude with other `--settings`, `--bare`, a different config dir, or without python3 removes the gate.
- Claude runs as the developer's OS user. Without a sandbox, nothing is tamper-proof at the OS level.
- The developer can always uninstall or disable it. That is intended: it is their tool.

## When an action is blocked or state is lost
- Do not look for another route: no different tool, subagent, shell redirect or path.
- Explain what was blocked and why, show the header, and resume at the earliest state that cannot be verified.

## Uninstall
1. Uninstall the plugin (`/plugin uninstall engineering-mentor@letscode-cli`), or remove your own hook entries from `~/.claude/settings.json`.
2. Remove the `Read(...engineering-mentor/**)` rule from `~/.claude/settings.json`.
3. Delete `~/.claude/mentor-state/`.
4. Remove any mentor section from `~/.claude/CLAUDE.md`.
