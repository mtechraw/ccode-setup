# Codex (`letscode codex`)

`install.sh` installs the [Codex CLI](https://developers.openai.com/codex/cli/) if missing. `--skip-codex` skips the client, its mentor integration and its Terminal profile.

## The command

`letscode codex` shows the rotating **aicode by mukesh** logo for two seconds (press any key to skip or set `LETSCODE_CLI_NO_BOOT=1`) and starts `codex`. Arguments are passed on, for example `letscode codex resume --last`.

## Automatic model choice

Sign in with the Codex CLI as usual. The launcher uses that login without an extra API key or Python packages. Routing applies to interactive Codex chats. Batch commands, pipes and plain `codex` keep the standard CLI behavior.

| Request | Model | Helper for that work |
|---|---|---|
| Quick fact, lookup or simple command | GPT-6 Luna | `quick` for read-only checks |
| Small change, explaining or debugging one file | GPT-6.2 Sol | `builder` for contained changes |
| New feature, design, difficult bug or many files | GPT-6.3 Astra | `expert` for difficult investigations |

See the [routing examples and decision rules](../README.md#codex) for a walkthrough.

Luna rates an eligible new request at low effort in an ephemeral thread with tools disabled. The classifier receives the last 1,000 characters of the answer and up to 4,000 characters of the request. Longer messages keep the first and last 2,000 characters. The classifier treats them as data. Uncertain ratings move up one level. A failed or invalid rating or a three-second timeout selects Astra. If Luna is absent from the catalog when a rating is needed, the configured model takes over.

- A short go-ahead such as “yes” keeps the previous model. Accepting a proposed plan uses Astra.
- Switching models can lose cached input. After Astra answers, the launcher keeps it for one hour from its latest answer or until compaction. Resumed and forked conversations start with Astra considered loaded. Above 90,000 context tokens, automatic routing prevents downgrades before checking model availability. The configured fallback can still apply.
- `letscode codex --model MODEL`, a selection with `/model`, and options that choose a model, provider or profile (`--oss`, `--local-provider`, `--profile`, `-c model=…`) turn off automatic routing. Nothing is sent for rating then. Start another launcher session to use automatic choice again. An active mentor task suspends routing.
- The model cannot change during an answer. Steering and interrupts pass through, and Esc also stops a message that is still being rated.
- An absent model uses the configured default. A model rejection or overload can retry once on that default before any output, approvals or tools. The screen warns about fallback. After work has started, the relay leaves an error visible to avoid duplicating actions. It never retries an interrupted turn.

## Helpers and Models tab

Ask Codex to use `quick`, `explorer` or `sweep` for lookups and searches, `researcher` for sourced investigation, `reviewer` for independent review, `builder` for implementation and `expert` for difficult problems. The launcher creates temporary [agent configuration files](https://developers.openai.com/codex/config-reference/) and sets `agents.max_concurrent_threads_per_session` to three by default. Set `LETSCODE_MAX_AGENTS` to 1–12 to adjust the session limit. It leaves your personal agent files alone. Codex decides when to delegate.

On WSL, Windows Terminal opens the chat on the left and a shell above the model dashboard on the right. The shell starts in the chat's working directory. Set `LETSCODE_CLI_NO_HUD=1` in your WSL profile to hide the dashboard, or run `LETSCODE_CLI_NO_PANES=1 letscode codex` to keep the chat in your current terminal.

On macOS, `letscode codex` opens the same layout in the current terminal with tmux. Click the dashboard to focus it. The same pane switches apply. SSH, existing tmux sessions and `LETSCODE_CLI_NO_PANES=1` keep your current layout. Disabling routing also skips the macOS dashboard.

On Linux or when using a single pane, run `letscode codex models` in another terminal. If several sessions are open, use `letscode codex models PID` with a listed process ID. Press **1–6** for Models, Overview, Metrics, Files, Commands and History. Use the arrow keys or Page Up/Down to scroll and **q** to close the dashboard.

Press **a** to open the [task board](../README.md#task-board-and-worktrees). Codex reports helper roles in place of private task descriptions. Run `letscode team open NAME codex` to start Codex in a named task’s worktree. The board reads live context size and usage windows from the relay when available, with session logs as a fallback. Only the session-wide helper limit applies in Codex.

Models shows each main or helper model, working or idle status, reported tokens and the reason for the choice. Token counts are per session and include cached input. They exclude the separate rating calls and are not a billing estimate. Other tabs read the normal Codex session log when available.

## Compatibility and recovery

The launcher connects the real Codex screen to the experimental [Codex app server](https://developers.openai.com/codex/app-server/) over a Unix socket in a private temporary directory. It opens no TCP port. The dashboard snapshot contains model status, fixed reason labels, counts and the session log path. It contains no prompts, replies or tool arguments. Codex still maintains its own normal history.

The protocol was checked with Codex CLI 0.180.0. If the relay or server fails, the launcher prints a warning and opens standard Codex, resuming the known thread when possible. If you started with options such as `--sandbox`, it prints the resume command instead, so that a chat never reopens with fewer restrictions. To bypass it explicitly, run `LETSCODE_NO_ROUTER=1 letscode codex`. After exit the socket is removed. Reopen with `letscode codex resume --last` or `letscode codex resume THREAD_ID` instead of using a temporary remote address printed on exit.

## The mentor in Codex

Codex can't install this repository's Claude plugin, so `install.sh` copies the parts:

| What | Where |
|---|---|
| Skill | `~/.agents/skills/engineering-mentor` (an older copy is moved to `~/.local/share/letscode-cli/backups/`) |
| Gate and rules | `~/.codex/hooks/engineering-mentor/` |
| Hooks | merged into `~/.codex/hooks.json`; your other hooks are kept, and the old file is saved as `hooks.json.bak-letscode-cli` |

> **First run:** type `/hooks` in Codex and trust the three engineering-mentor hooks. Codex skips new or changed hooks until you do, so the gate is off until then. Check again after an update.

What differs from Claude Code:

- Start with `$engineering-mentor` and end with `$engineering-mentor off`. `APPROVE IMPLEMENTATION` and `LOCK IMPLEMENTATION` work the same way.
- While locked, the gate also refuses any tool it doesn't recognise, including starting subagents.
- During a task it also protects `~/.codex/config.toml`, `~/.codex/hooks.json`, `~/.codex/hooks/` and `~/.codex/AGENTS.md`.

State is in `~/.codex/mentor-state/sessions/` and is safe to delete.

## Uninstall

1. Remove the three entries that mention `hooks/engineering-mentor/` from `~/.codex/hooks.json`.
2. Delete `~/.codex/hooks/engineering-mentor`, `~/.codex/mentor-state` and `~/.agents/skills/engineering-mentor`.

This keeps the `letscode` command for Claude Code. To remove that too, see the [README](../README.md#uninstall).
