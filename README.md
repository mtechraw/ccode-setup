<div align="center">

# letscode

**One command for [Claude Code](https://code.claude.com/docs/en/overview) and [Codex](https://github.com/openai/codex), with automatic model selection, a shared task board and isolated Git worktrees.**

```bash
letscode claude    # open Claude Code
letscode codex     # open Codex
```

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Platforms](https://img.shields.io/badge/platforms-Windows%20(WSL)%20%7C%20Linux%20%7C%20macOS-informational)

[Install](#install) · [First session](#your-first-five-minutes) · [Activity](#read-the-activity-view) · [Task commands](#task-command-reference) · [Helpers](#choose-a-helper) · [Claude routing](#claude) · [Codex routing](#codex)

[Settings](#settings) · [Privacy](#privacy-and-local-data) · [Update](#update) · [Troubleshooting](#troubleshooting) · [Uninstall](#uninstall)

</div>

## What is Letscode?

Letscode is a terminal launcher for two AI coding tools, Claude Code and Codex. You pick the client. Letscode starts it in your project, chooses a model for each request when automatic routing is enabled, and shows what the session is doing. You still use your existing account, permissions and billing for that client.

For a quick question, open a chat in your project and ask it. For a change that needs its own branch, create a named task. You can follow the work from another terminal, leave a note for the next session and review the diff before integrating it.

![Example activity view with three task columns and highlighted changes to a parser and its tests](docs/activity.svg)

*Example with sample data. The terminal stacks the task groups when space is tight. The numbers next to the file changes count added and removed lines.*

### Start with the job you want to do

| Your goal | Where to start | What happens |
|---|---|---|
| Ask about code or fix a small bug | `letscode claude` or `letscode codex` | Opens an interactive chat in the current folder. Edits can affect this checkout. |
| See what changed without starting a chat | `letscode activity` | Opens a read-only Git view with local task records. It makes no model calls. |
| Watch an existing Codex session | `letscode codex models` | Attaches to a running routed session. Press **a** for tasks, changes, helpers and usage. |
| Inspect a Claude session | Type `/hud` in Claude | Shows metrics, touched files, commands and turn history. In the model pane, **a** opens the activity view. |
| Keep an experiment separate from current edits | [Start a named task](#run-a-task-in-isolation) | Creates a branch and another working folder at the current commit. |
| Learn why a change works before implementation | [Use the optional mentor](#optional-mentor) | Guides you through the plan, knowledge check and implementation approval. |

### Which parts do I need?

- **Launcher** means the `letscode` command you run in a shell. The GitHub repository and Claude plugin marketplace both use `letscode-cli`.
- **Router** means the part that chooses a model inside the client you started. Starting Claude never switches the conversation to Codex, or vice versa.
- **Helper** means a temporary AI worker in the current chat. An explorer can trace a function while a reviewer checks a patch. Helper calls can consume account usage.
- **Task** means a named, persistent record with a goal, file scope, verification steps, progress notes and a Git worktree. A task can outlive a chat. A helper can finish without changing a task’s status.
- **Worktree** means a second folder linked to the same Git repository. It has its own checked-out branch and files. Dependencies, ignored files and local environment settings may need separate setup.

### What happens automatically?

| Letscode handles | You decide |
|---|---|
| Starts the chosen client and passes through its arguments | Which client, repository and account to use |
| Rates eligible requests and selects a model | Whether to pin a model and when to authorize tools |
| Makes seven helper roles available to the client | Which jobs to delegate and which files each helper should work on |
| Refreshes the activity view while it is open | Which tasks to create, update, review and retire |
| Records task notes you or a helper explicitly add | When to run tests, commit, push or merge |

Interactive launches show the rotating **aicode by mukesh** logo for two seconds. Press any key to skip it. The launchers leave the normal startup of plain `claude` and `codex` alone. Installed plugins and optional skills can still be available in those clients.

### Supported systems

| | Windows (WSL 2) | Linux | macOS |
|---|:---:|:---:|:---:|
| Automatic model choice, helpers and Git task board | ✅ | ✅ | ✅ |
| Engineering mentor | ✅ | ✅ | ✅ |
| Boot screen | ✅ | ✅ | ✅ |
| Three-part window with the live model list | ✅ | – | ✅ (tmux) |

On macOS, both commands split the current terminal with tmux. Linux uses a single pane. Windows requires WSL.

## Install

Run `./install.sh` in a terminal to see numbered steps, green progress bars and a summary with elapsed time. Each bar counts operations within that step. A spinner marks work with an unknown duration. Set `NO_COLOR=1` to disable color. Redirecting output automatically switches to plain logs.

Run `./install.sh` from a checkout or extracted source archive using Bash. Setup checks Git, Python 3.9+ with `curses`, terminal tools and download dependencies including curl. It installs missing packages through Homebrew on macOS, or apt, dnf or pacman on Linux and WSL. Package installation may prompt for administrator access. Use a UTF-8 terminal for the symbols.

| Setup | Requirements | From the cloned `letscode-cli` directory |
|---|---|---|
| Claude and Codex | Accounts for [Claude Code](https://code.claude.com/docs/en/setup) and [Codex CLI](https://developers.openai.com/codex/cli/) | `./install.sh` |
| Claude only | Claude Code with access to Haiku, Sonnet and Opus | `./install.sh --skip-codex` |
| Codex only | Codex access | `./install.sh --skip-plugins` |
| Local task tracking only | Git and a repository with at least one commit | `./install.sh --skip-plugins --skip-codex` |

Run `./install.sh --dry-run` to preview setup. Use `--local-only` for the bundled launcher and appearance without package downloads or plugin registration. This differs from `--local`, which only selects the local marketplace.

Setup reuses installed clients. Install missing clients and Homebrew separately or supply independently reviewed lowercase SHA-256 digests for the exact bootstrap scripts via `LETSCODE_CLAUDE_SHA256`, `LETSCODE_CODEX_SHA256` and `LETSCODE_HOMEBREW_SHA256` as needed. Setup stops before executing a script if its digest is missing or different. These checks cover the bootstrap scripts only. Review their downstream downloads separately. Sign in when you first open each one. The Codex-only path includes routing and helper definitions and skips the optional mentor integration.

To try the Git view without installing anything, run `./extras/letscode activity /path/to/your/project` from this clone.

### Windows

letscode runs inside WSL and opens its windows in Windows Terminal.

1. In **PowerShell as administrator**, install WSL, then restart your PC. Skip this if you already have it.

   ```powershell
   wsl --install
   ```

2. Install [Windows Terminal](https://aka.ms/terminal) if you don't have it. Windows 11 includes it.
3. Open your Linux distribution and follow the Linux steps below. Restart Windows Terminal after setup to load the profiles.

### Linux

1. Extract the repository archive or clone it with Git. From the project folder run `./install.sh`. With Git, the full sequence is

   ```bash
   git clone https://github.com/mtechraw/letscode-cli.git
   cd letscode-cli
   ./install.sh
   ```

2. Open a new terminal and run `letscode claude` or `letscode codex`.

### macOS

1. Run `./install.sh` from the extracted project or use Git below. Accept any prompts for Apple Command Line Tools and [Homebrew](https://brew.sh/). Setup uses Homebrew to install tmux when needed.

   ```bash
   git clone https://github.com/mtechraw/letscode-cli.git
   cd letscode-cli
   ./install.sh
   ```

2. If the installer says `~/.local/bin` is missing from PATH, add it to your shell profile.

   ```bash
   echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
   ```

3. Open a new terminal and run `letscode claude` or `letscode codex`.

### What the installer changes

| Change | Where |
|---|---|
| Adds this repository as a plugin marketplace and installs both plugins | Claude Code's user settings |
| Installs the [agent-skills](https://github.com/addyosmani/agent-skills) and superpowers skill packs | Claude Code's user settings; they also work in plain `claude` |
| Adds one read-only permission for the mentor's own files | `~/.claude/settings.json` (backup: `settings.json.bak-letscode-cli`) |
| Installs the `letscode` command | `~/.local/bin/letscode`, with its parts in `~/.local/share/letscode` |
| Installs FiraCode Nerd Font | your user fonts; no administrator rights needed |
| Sets up the mentor for Codex, if Codex is installed | `~/.agents/skills` and `~/.codex` |
| On WSL, adds LetsCode profiles with FiraCode Nerd Font and the **LetsCode Charcoal** scheme. Pale blue text, a mint cursor and colorful accents sit on dark charcoal (`#181818`) | A Windows Terminal fragment leaves your regular Debian or other WSL profile and `settings.json` alone. |

You can run it again safely. Options:

| Option | Effect |
|---|---|
| `--skip-codex` | Skips Codex CLI, its mentor integration and its Terminal profile |
| `--skip-skills` | Doesn't install the two skill packs |
| `--skip-plugins` | Skips Claude Code, plugins and mentor integration. Installs Codex unless `--skip-codex` is set. |
| `--local` | Loads the plugins from the cloned folder instead of GitHub |

<details>
<summary><b>Install only the plugins, by hand</b></summary>

In Claude Code:

```
/plugin marketplace add mtechraw/letscode-cli
/plugin install letscode-cli-hud@letscode-cli
/plugin install engineering-mentor@letscode-cli
```

Install just one of them if that's all you want. `letscode-cli-hud` only works in sessions started with `letscode claude`; run `./install.sh --skip-plugins` to add that command.

To offer the plugins to everyone who opens a shared project, merge [`extras/team-project-settings.json`](extras/team-project-settings.json) into its `.claude/settings.json`.

</details>

## Usage

### Your first five minutes

1. Open a shell in the project you want to work on. Check `git status --short --branch` so you recognize any changes that already exist.
2. Run `letscode --help` to verify installation, then choose `letscode claude` or `letscode codex`.
3. Try a read-only request such as “Find the entry point, explain how requests reach it and cite the files. Do not edit anything.”
4. Check the chosen model with `/route` in Claude or `letscode codex models` in a second shell for Codex. If several sessions are listed, use `letscode codex models PID` with the number for your session.
5. Run `letscode activity` in a second shell in the same project. An empty task list is normal. After a tracked file changes, the diff appears on the next refresh. Press **q** to close the board. The chat continues.

### Shell commands

```bash
letscode claude                      # Claude Code, in the current folder
letscode claude "fix the login bug"  # start with a question
letscode claude --resume             # any claude option works
letscode claude --model opus         # always use this model
letscode claude -p "summarize this"  # plain claude, no window

letscode codex                       # Codex, in the current folder
letscode codex resume --last         # continue a conversation
letscode codex --model MODEL         # disable automatic selection
letscode codex models                # Codex models and activity, in another terminal

letscode activity                    # watch tasks and tracked Git changes
letscode team --help                 # manage task worktrees for either client
```

The launcher forwards additional client arguments. Piped input, redirected output, `claude -p` and `codex exec` go through the ordinary client without interactive routing or extra panes. Use `letscode --help` to list launcher commands.

### Inside Claude Code

Type these slash commands at the chat prompt. The terminal shortcuts in the activity view belong to a different pane.

| Command | What it does |
|---|---|
| `/route` | Shows the current model choice |
| `/route haiku`, `/route sonnet`, `/route opus` | Uses that model for every question |
| `/route auto` | Lets letscode choose again |
| `/hud` | Opens or closes the dashboard |
| `/engineering-mentor` | Starts a mentor task; `/engineering-mentor off` ends it |

### Inside Codex

The Codex chat accepts its regular commands. Use `/model` to choose a model manually. Start another routed chat to return to automatic selection. To pick up your latest thread from a shell, run `letscode codex resume --last`.

In the Codex **model pane**, keys **1–6** open Models, Overview, Metrics, Files, Commands and History. Models shows the selected model, helper roles, token counts and the reason for the choice. Other tabs rely on available session logs. Press **a** to enter Activity. Its keys **1–5** now control the activity tabs. Press **q** once to return to the model pane and again to close that pane.

### Split panes on macOS and Windows

The chat starts on the left. Click either right-hand pane to use it. On macOS, you can also press **Ctrl+B** followed by an arrow to change panes or **z** to zoom the selected pane. Press **a**, then **4** in the model pane to see usage.

- **Terminal:** a normal shell in the same folder. It stays open when the chat ends; close it with `exit`.
- **Model list:** the model on the chat (`main`) and on helpers (`sub`), what each has used in this session, and why the model was picked. It closes with the chat. The 5h limit is one figure for your whole account, because Claude Code doesn't report it per model.

On macOS, each launch uses a private tmux server in the current terminal. Launching inside an existing tmux session or over SSH keeps the current layout. On WSL, your folder and arguments carry over to the new window. Use `LETSCODE_CLI_NO_PANES=1` to keep shell-only environment variables on WSL.

### Settings

Set a variable before the command to try it for one launch. For example, `LETSCODE_MAX_AGENTS=2 LETSCODE_CLI_NO_PANES=1 letscode codex` opens Codex in this terminal with a two-helper limit. To keep a setting, export it in the shell profile used by your launcher. A separate Windows Terminal pane can have its own environment.

| Variable | Effect |
|---|---|
| `LETSCODE_CLI_NO_PANES=1` | Stays in the current terminal, without side panes |
| `LETSCODE_CLI_NO_BOOT=1` | Skips the boot screen (any key also skips it) |
| `LETSCODE_CLI_NO_HUD=1` | Keep the shell and hide the model pane for either client on macOS or for Codex on WSL |
| `LETSCODE_NO_ROUTER=1` | Open Codex without the routing relay or its temporary helper settings |
| `LETSCODE_NO_PREVIEW=1` | Hide automatic previews in model panes and Tasks. The explicit Diff tab remains available. On WSL this keeps the session in the current terminal. |
| `LETSCODE_PRIVACY=1` | Hide LetsCode dashboards, activity and side panes. Claude runs directly without HUD routing. Client chat, status lines, provider requests and client history are unaffected. |
| `LETSCODE_MAX_AGENTS` | Concurrent helpers per session, 1–12, default 3 |
| `LETSCODE_MAX_HAIKU`, `LETSCODE_MAX_SONNET`, `LETSCODE_MAX_OPUS` | Optional Claude limits by model tier for ordinary helper launches |
| `LETSCODE_ISOLATE_BUILDERS=1` | Have Claude create an independent worktree for each builder |
| `LETSCODE_STALE_MINUTES` | Minutes without reported changes before the board flags a task or helper, default 10 |

## Task board and worktrees

Press **a** in either model pane to see the current session. For a standalone Git board, run `letscode activity` or `letscode activity ~/projects/api ~/projects/web`. The standalone view has no connection to a chat.

### Read the activity view

The top lists **Running**, **Waiting** and **Review & results**. A filled blue dot marks activity, a hollow amber dot marks a wait or quiet period, a check marks completion and a cross marks failure. The time beside a running helper is its age. For a named task it measures time since its last update. A helper working on a named task can appear alongside that task.

**Live changes** compares tracked files on disk against the selected repository’s current commit, called `HEAD`. It includes staged and unstaged edits together. Green `+` rows show additions and red `-` rows show removals. Line numbers refer to the new file for additions and the old file for removals. The clock marks when the display first saw this version of the diff. It does not identify who edited a file.

The model panes show a short preview when there is room. For a terminal-only preview of the same changes, run `git diff HEAD` in the selected folder. Press **a** for the full activity controls. Use **[** and **]** in Tasks or Diff to cycle through those folders and their active task worktrees.

| Key | View |
|---|---|
| **1** | Task summary above the live diff. Press **p** to switch between the summary and detailed scopes, checks and recent progress. |
| **2** | Tracked changes against HEAD, refreshed every two seconds. Use **[** and **]** to switch repositories and task worktrees. Large diffs stop at 64 KiB. |
| **3** | Helpers, elapsed time, last reported activity, tokens and effort where available |
| **4** | Context window, remaining context, usage limits, reset times and estimated routing cache lifetime when reported. Claude also shows session token totals by model, excluding cache reads. |
| **5** | Toggle colour with **c**, wrapping with **w**, or adjust the quiet threshold with **+** and **-** for this view |
| **Tab**, **←**, **→** | Switch views |
| **↑**, **↓**, **PgUp**, **PgDn** | Scroll |
| **q** or **Esc** | Return to the model pane or exit the standalone board |

The standalone view has no active session, so Agents and Usage may be empty. View settings last until you leave the board. A quiet warning is a prompt to investigate. It never stops a process. Cache time follows the router's one-hour estimate and cannot confirm a provider cache hit.

### Choose a helper

| Role | Use it for | Claude | Codex |
|---|---|---|---|
| `quick` | Lookups and reading check results | Haiku | Luna |
| `explorer` | Trace a code path with file and line references | Haiku | Luna |
| `sweep` | Find all matches or group repeated failures | Haiku | Luna |
| `builder` | Implement and verify a scoped change | Sonnet | Sol |
| `researcher` | Investigate a question and cite sources | Sonnet | Sol |
| `reviewer` | Check a patch against its acceptance criteria | Sonnet | Sol |
| `expert` | Investigate difficult bugs and design decisions | Opus | Astra |

These are the default model choices. Codex uses the configured default when a requested model is unavailable.

To delegate clearly, include the role, working directory, scope and expected result in the chat. For example, “Ask an explorer to find every caller of read_rows. Ask a reviewer to check the current diff for blank-line handling. Both should report file and line numbers without edits.” The client controls delegation, available tools and permissions.

### Run a task in isolation

From a Git repository with a commit, create a named branch and a sibling worktree from HEAD. Uncommitted edits stay in the original checkout.

```bash
letscode team start parser "Handle blank lines" --scope "parser.py and tests" --check "python3 -m unittest"
letscode team list
letscode team show parser
letscode team open parser codex     # or letscode team open parser claude
```

For example, if you ran this from `~/projects/ledger`, the new folder is `~/projects/ledger-letscode-parser` and the branch is `letscode/parser`. The original folder stays on its current branch. The goal, scope and check are recorded instructions. The launcher does not enforce a file allowlist or run the check for you.

The open command starts the selected client inside the verified worktree. Give the builder the task name and scope. No prompt is submitted automatically. Use the same task name from either checkout to exchange progress and requests.

```bash
letscode team note parser "Blank lines handled. Running tests."
letscode team update parser review "Tests passed. Check whitespace handling."
```

Use `letscode team update NAME STATE "note"` to record a transition. A useful note says what happened and what remains.

| State | When to use it |
|---|---|
| `running` | Work has started or resumed. New tasks begin here. |
| `waiting` | A decision or dependency is missing. Put the question in the note. |
| `review` | The patch is ready to inspect. Include the checks you ran. |
| `failed` | The attempt stopped. Include the failure and how to reproduce it. |
| `completed` | You have accepted the result and are ready to retire the worktree. |

In the task folder, inspect `git status --short`, review `git diff HEAD` and run the recorded check. Untracked files only appear in the status output. After committing, compare the task branch with the intended base branch to review committed changes. For example, run `git diff master...letscode/parser` if your base is `master`.

Ask a separate `reviewer` to check the worktree and report findings. Task states are `running`, `waiting`, `review`, `completed` and `failed`. Review and integration are manual. After committing and integrating the work, run these commands from the original checkout.

```bash
letscode team update parser completed "Reviewed and integrated"
letscode team clean parser
```

Cleanup keeps the branch and refuses changed, untracked or ignored files. The task record and `PROGRESS.md` live under the shared Git directory in `letscode/tasks/<name>`. Notes persist locally and are visible to other worktrees. Keep credentials out of them. Use a fresh name for each task. Claude's optional automatic builder isolation is separate from named tasks. Leave it off when assigning an existing worktree.

### Task command reference

| Command | Effect |
|---|---|
| `letscode team start NAME "goal" --scope "files" --check "command"` | Creates the worktree and saves its initial task record. Use 1–48 letters, digits, underscores or dashes, beginning with a letter or digit. |
| `letscode team list` | Lists this repository’s saved tasks, states and latest notes. |
| `letscode team show NAME` | Prints the path, goal, scope, verification steps and full progress history. |
| `letscode team open NAME claude` or `letscode team open NAME codex` | Checks the worktree and branch, then starts the chosen client in that folder. |
| `letscode team note NAME "message"` | Adds a timestamped entry while keeping the current state. |
| `letscode team update NAME STATE "message"` | Changes the state and appends the note. |
| `letscode team clean NAME` | Removes a clean, completed worktree. Keeps the branch and task history. |

## Optional mentor

Use this when you want to understand a change before allowing implementation. In Claude, start with `/engineering-mentor`. In Codex, follow the [activation and hook setup instructions](docs/codex.md#the-mentor-in-codex). A normal launch leaves this workflow inactive.

The mentor helps you plan, checks your understanding and waits for separate approval. While locked, the gate restricts edits and commands with side effects. Passing the assessment and approving the current plan are separate steps. Read the [mentor guide](docs/mentor.md) for the controls and limitations. The mentor is session-specific. A task's `review` or `completed` label has no effect on the gate.

## Built-in skills

Claude uses these by itself when they fit the task. You can also type the command.

| To | Type | Comes from |
|---|---|---|
| Find bugs in your changes | `/code-review` | Claude Code |
| Check your changes for security problems | `/security-review` | Claude Code |
| Clean up changed code | `/simplify` | Claude Code |
| Review quality, design and performance | `/agent-skills:review` | agent-skills |
| Find the cause of a bug and fix it | `/agent-skills:debugging-and-error-recovery` | agent-skills |
| Harden code against attacks | `/agent-skills:security-and-hardening` | agent-skills |
| Write tests first | `/agent-skills:test` | agent-skills |
| Plan and build a feature in steps | `/agent-skills:plan`, `/agent-skills:build` | agent-skills |
| Check that a release is ready | `/agent-skills:ship` | agent-skills |
| Design, plan and carry out larger work | `/superpowers:brainstorming` | superpowers |

Type `/` in the chat to see all of them. The two packs are independent projects with their own licenses, and they are installed from their own sources. Superpowers asks more questions before it builds something; to turn it off, run `claude plugin disable superpowers@anthropic-plugin-directory`.

## How models are chosen

Both launchers use the same request rating to choose reasoning effort for the main answer. Quick lookups use **low**, everyday coding uses **medium**, and complex changes use **high**. Borderline requests use the higher level. A simple “continue” keeps the previous effort. The model pane shows the requested level. Claude may cap or omit it, and Codex uses the model's advertised default if the level is unavailable.

On turns where Codex keeps Astra without a rating, it estimates effort locally from the request. This adds no model calls. Manual model selection and mentor sessions bypass automatic effort selection. To keep the model automatic and set effort yourself, launch with `letscode claude --effort high` or `letscode codex -c 'model_reasoning_effort="high"'`.

### Claude

Haiku rates eligible prompts. The router uses the request, recent context, cached conversation and any manual selection to decide which model answers.

| Your message | Model |
|---|---|
| A quick question, a lookup, one simple command | Haiku |
| Everyday coding: a small change, explaining or debugging one file | Sonnet, or Opus if Opus already has this chat loaded (switching would cost more) |
| A new feature, a design, a hard bug, work across many files | Opus |
| "yes" or "go on" | Opus after a plan, otherwise the model already working |
| A slash command, or no rating within 3 seconds | Opus |

- If a question turns out harder than it looked, the model hands over to a stronger one during the turn.
- In a chat over 90,000 tokens the model never moves down, because loading the chat into another model costs more than it saves.
- During a mentor task the choice is off, and your own `/model` answers.

**Privacy and cost:** a rating sends the start and end of your question and the end of the last answer to Haiku, through your own Claude account. It counts toward your usage. The project has no telemetry, and the model list is a private file in `~/.local/state/letscode-cli` that never contains your messages.

### Codex

For a fresh interactive chat, `letscode codex` uses Luna to estimate how much work a request needs. The rating is a separate, low-effort call in a temporary thread with tools disabled. The router uses the resulting label to choose the model that will answer. It can change the model between answers. The helper roles in the table above are separate from this decision.

| Example request in a fresh chat | Rating | Model that answers |
|---|---|---|
| “What command prints the current Git branch name?” | `small` | GPT-6 Luna (`gpt-6-luna`) |
| “Fix a typo in one error message in parser.py and update its unit test.” | `normal` | GPT-6.2 Sol (`gpt-6.2-sol`) |
| “Design and implement a new multi-repository task scheduler with persistence and recovery.” | `complex` | GPT-6.3 Astra (`gpt-6.3-astra`) |

The examples illustrate the expected choices. Ratings can vary. Luna sees up to 4,000 characters from the request and the last 1,000 characters of the preceding answer. Uncertain ratings move up a tier. `small-or-normal` selects Sol and `normal-or-complex` selects Astra.

#### Why did a simple question go to Astra?

The router considers the conversation as well as the latest message. Check these rules in order.

1. **Manual choice.** Starting with `letscode codex --model MODEL` or choosing `/model` suspends automatic selection for the launcher session. An active mentor task also suspends routing. Plain `codex`, batch commands and `LETSCODE_NO_ROUTER=1 letscode codex` skip the routing relay.
2. **Recent Astra use.** After Astra finishes an answer, the router favors Astra for an hour from that answer. Another completed Astra answer restarts the timer. Resuming or forking a chat starts with the same assumption. A completed context compaction clears the timer. This is a cache estimate.
3. **Short replies.** A recognized go-ahead such as “go on” generally keeps the previous model. It selects Astra if the previous reply looks like a question asking for approval of a plan or implementation, or if there is no previous model. Slash-prefixed text that reaches the router also selects Astra.
4. **New requests.** Other eligible prompts get a rating. If the rating fails, is invalid or takes longer than three seconds, the router selects Astra.
5. **Long conversations.** Above 90,000 tokens in the latest reported context, the router prevents a downgrade from the previous model. At exactly 90,000 this rule does not apply.
6. **Availability.** If Luna is unavailable for rating or the chosen model is absent from the model catalog, Letscode warns you and uses the configured default. A qualifying rejection or overload can trigger one retry on that default before visible output, tool activity or an approval. The relay avoids replaying work after it starts.

#### Check a decision yourself

Start `letscode codex` without a model flag. In another terminal run `letscode codex models`. The Models tab shows the main model and its reason. Look for `small`, `normal`, `complex`, `Astra already loaded`, `long chat` or `configured fallback`. Try the Git lookup first. Use a fresh chat for an independent comparison because a resumed chat starts with the Astra timer active. Requests to edit files are real tasks if submitted in a chat.

The relay uses the experimental Codex app server over a private Unix socket. See [Codex routing and recovery](docs/codex.md) for additional override flags, costs and recovery instructions.

## Privacy and local data

| Data | Location and lifetime |
|---|---|
| Installed commands and modules | `~/.local/bin/letscode` and `~/.local/share/letscode/`, updated by the installer |
| Claude model pane | Per-run JSON under `~/.local/state/letscode-cli/` with the working directory, model choices, usage and helper descriptions. Normally removed when the pane closes. |
| Codex relay | Private temporary folder containing the local socket, helper configuration and display snapshot. The client maintains its own session history. |
| Named tasks | `letscode/tasks/NAME/` under the directory printed by `git rev-parse --git-common-dir`. Shared across that repository’s worktrees and retained after cleanup. |
| Activity view | Reads local Git changes and task data. Its diff preview can show sensitive tracked content. Use `LETSCODE_PRIVACY=1` before screen sharing. Command views mask common credential markers but cannot identify every secret. |

The AI clients send requests to their providers using your account. Automatic rating can send parts of your current request and the preceding response, and helper work can add usage. Keep credentials out of prompts and notes. A worktree separates files and branches while retaining access to the same repository and local environment.

## Update

Open your existing clone. If its remote points to the old repository, run `git remote set-url origin https://github.com/mtechraw/letscode-cli.git` first.

The installer detects a renamed marketplace from this checkout or GitHub repository. It disables duplicate user plugins after their replacements are enabled. It keeps the old marketplace and plugin data. Update any project plugin IDs to match [the shared settings](extras/team-project-settings.json). In shell startup files, use `LETSCODE_CLI_NO_BOOT`, `LETSCODE_CLI_NO_PANES` and `LETSCODE_CLI_NO_HUD` for the launcher switches. The command remains `letscode`.

```bash
git pull --ff-only
./install.sh
```

Keep any installer flags you used previously, such as `--local`. Restart `letscode claude` or `letscode codex` to pick up the changes. Run `letscode team --help` to check that the updated launcher is on your PATH.

## Troubleshooting

| Problem | Fix |
|---|---|
| `letscode: command not found` | Add `export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc` (or `~/.zshrc`) and open a new terminal. |
| The model list says there's no data | Run `claude plugin update letscode-cli-hud@letscode-cli`, close the window and run `letscode claude` again. |
| The board shows no session data | Run the board from a model pane with **a**. A standalone board only monitors Git and local tasks. |
| A new file is missing from Diff | The view compares tracked files against HEAD. Check `git status --short` for untracked files. |
| The activity view says Git diff is unavailable | Run `git status` in the selected folder and check it has a commit. Press **[** or **]** to select another worktree. |
| A task name is already in use | Run `letscode team show NAME` to inspect it. Retired tasks keep their names and history. Choose a new name for a new task. |
| Cleanup refuses the worktree | Check `git status --short --ignored` inside the task folder. Save any needed files and review ignored build products before retrying. |
| Codex models shows no session | Start an interactive routed session first. Check that `LETSCODE_NO_ROUTER` is unset and that the client did not fall back to plain Codex. |
| The terminal reports a curses error | Run `python3 -c "import curses"` and check `echo "$TERM"` in an interactive terminal. Use a terminal with a matching terminfo entry. |
| `letscode-cli: command not found` | Use `letscode claude` or `letscode codex` to open a workspace. |
| Missing side panes on macOS | Check `tmux -V` and launch in a fresh local terminal outside tmux with `LETSCODE_CLI_NO_PANES` unset. The Codex model pane needs the router. |
| Symbols look wrong | Choose **FiraCode Nerd Font** in your terminal's settings. |

## Uninstall

Review `letscode team list` in each project first. Uninstalling the launcher leaves task worktrees, branches and progress notes in place. If you want to retire a completed worktree, use `letscode team clean NAME` before uninstalling.

```bash
claude plugin uninstall letscode-cli-hud@letscode-cli
claude plugin uninstall engineering-mentor@letscode-cli
claude plugin marketplace remove letscode-cli
# the skill packs, if you don't want to keep them:
claude plugin uninstall agent-skills@addy-agent-skills
claude plugin uninstall superpowers@anthropic-plugin-directory
rm -f ~/.local/bin/letscode
rm -rf ~/.local/share/letscode ~/.local/state/letscode-cli
```

On Windows, also delete the folder `%LOCALAPPDATA%\Microsoft\Windows Terminal\Fragments\letscode-cli`. For Codex, see [docs/codex.md](docs/codex.md#uninstall).

## Development

The installer copies the launchers and Python modules into the user installation. After editing a file in `extras/`, use `./extras/letscode activity` to try the checkout directly or rerun the installer to refresh the installed copy. The `--local` flag controls the Claude plugin source.

After changing the activity view or its colours, run `python3 docs/make-activity.py` to redraw `docs/activity.svg` from the real view.

```
extras/                      launchers, boot screen, model panes, shared board, task commands and tests
plugins/letscode-cli-hud/           model choice, helpers and dashboard (TypeScript)
plugins/engineering-mentor/  mentor skill, rules and gate hook
install.sh                   the installer
```

The [security workflow](.github/workflows/security.yml) runs on pushes, pull requests, merge queues, manual requests and Monday mornings UTC. It runs the Python and HUD tests offline in a disposable container. Separate jobs run ShellCheck (errors), Bandit (medium and high), local Semgrep rules via OpenGrep, Gitleaks across fetched history, OSV-Scanner on dependency manifests and CodeQL for Python and JavaScript/TypeScript. CodeQL results stay on the runner. A finding fails the job and the log lists its rule and path.

To enforce the checks, require **Security gate** in the default branch ruleset after the first successful workflow run. Require a pull request with an independent approval and dismiss stale approvals after new commits. Review changes to the workflow, scanner rules and test fixtures alongside application changes. The workflow itself cannot enforce these repository settings.

Run the tests:

```bash
claude plugin test plugins/letscode-cli-hud
python3 -I extras/tests/test_letscode_cli.py
python3 -I extras/tests/test_boot.py
python3 -I extras/tests/test_letscode.py
python3 -I extras/tests/test_codex_router.py
python3 -I extras/tests/test_codex_relay.py
python3 -I extras/tests/test_letscode_cli_models.py
python3 -I extras/tests/test_install.py
python3 -I extras/tests/test_team.py
python3 -I plugins/engineering-mentor/tests/test_mentor_gate.py
```

`./install.sh --local` loads the plugins from your clone, so your edits apply the next time you run `letscode claude`. Issues and pull requests are welcome.

There is also an optional status line, which needs Node.js: copy [`extras/statusline.sh`](extras/statusline.sh) to `~/.claude/`, make it executable, and add this to `~/.claude/settings.json`:

```json
"statusLine": { "type": "command", "command": "~/.claude/statusline.sh", "padding": 2 }
```

## License

[MIT](LICENSE) © Mukesh Rawat. FiraCode Nerd Font is included under the [SIL Open Font License 1.1](assets/fonts/LICENSE-OFL.txt).

This is an independent project. It is not affiliated with or endorsed by Anthropic or OpenAI.
