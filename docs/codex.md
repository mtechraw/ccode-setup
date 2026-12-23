# Codex (`letscode`)

`install.sh` also sets up the [Codex CLI](https://github.com/openai/codex). Use `--skip-codex` to leave it alone.

## The launcher

`letscode` shows the rotating **aicode by mukesh** logo for two seconds (press any key to skip or set `CCODE_NO_BOOT=1`) and starts `codex`. Arguments are passed on, for example `letscode resume --last`.

`letscode codex` does the same, and `letscode claude` opens the Claude Code workspace (`ccode`) instead. To ask Codex a question that is only the word "claude", type `letscode codex claude`.

On WSL with Windows Terminal it opens its own window in the same folder, with a sidebar on the right:

- Click the sidebar and press **1–5** for Overview, Metrics, Files, Commands and History. The arrow keys and Page Up/Down scroll.
- It reads the active Codex session's recorded usage, tools, file activity and commands. Files also shows Git changes.
- Cost shows as unreported when Codex gives no billing figure.
- The sidebar closes when Codex exits. `CCODE_NO_HUD=1 letscode` starts without it.

On Linux and macOS, `letscode` runs in the current terminal without the sidebar.

## The mentor in Codex

Codex can't install this repository's Claude plugin, so `install.sh` copies the parts:

| What | Where |
|---|---|
| Skill | `~/.agents/skills/engineering-mentor` (an older copy is moved to `~/.local/share/ccode/backups/`) |
| Gate and rules | `~/.codex/hooks/engineering-mentor/` |
| Hooks | merged into `~/.codex/hooks.json`; your other hooks are kept, and the old file is saved as `hooks.json.bak-ccode` |

> **First run:** type `/hooks` in Codex and trust the three engineering-mentor hooks. Codex skips new or changed hooks until you do, so the gate is off until then. Check again after an update.

What differs from Claude Code:

- Start with `$engineering-mentor` and end with `$engineering-mentor off`. `APPROVE IMPLEMENTATION` and `LOCK IMPLEMENTATION` work the same way.
- While locked, the gate also refuses any tool it doesn't recognise, including starting subagents.
- During a task it also protects `~/.codex/config.toml`, `~/.codex/hooks.json`, `~/.codex/hooks/` and `~/.codex/AGENTS.md`.

State is in `~/.codex/mentor-state/sessions/` and is safe to delete.

## Uninstall

1. Remove the three entries that mention `hooks/engineering-mentor/` from `~/.codex/hooks.json`.
2. Delete `~/.codex/hooks/engineering-mentor`, `~/.codex/mentor-state` and `~/.agents/skills/engineering-mentor`.
3. Delete `letscode` and `letscode-hud` from `~/.local/bin`.
