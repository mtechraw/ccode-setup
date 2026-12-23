<div align="center">

# letscode

**One command for [Claude Code](https://code.claude.com/docs/en/overview) and [Codex](https://github.com/openai/codex), with automatic model selection for both tools.**

```bash
letscode claude    # open Claude Code
letscode codex     # open Codex
```

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Platforms](https://img.shields.io/badge/platforms-Windows%20(WSL)%20%7C%20Linux%20%7C%20macOS-informational)

[Install](#install) · [Usage](#usage) · [How models are chosen](#how-models-are-chosen) · [Troubleshooting](#troubleshooting) · [Uninstall](#uninstall)

</div>

## What you get

Both commands open with a centered, rotating **aicode by mukesh** logo. It runs for two seconds on each interactive launch. Press any key to skip it. The terminal draws the logo directly, so no image files or graphics packages are needed. Plain `claude` and `codex` keep their usual startup.

- **Claude model choice.** Quick questions go to Haiku, everyday coding to Sonnet, and complex or new work to Opus.
- **Parallel helpers.** Up to three subagents work at the same time on independent parts of a task.
- **A three-part window** on Windows Terminal: the chat, a normal terminal, and a live list of the models at work.
- **Coding skills, ready to use**: code review, debugging, testing, security checks and more. See [Built-in skills](#built-in-skills).
- **A dashboard** (`/hud`) with metrics, files, commands and history.
- **An engineering mentor** (`/engineering-mentor`) that makes sure you understand a change before Claude writes it. See [docs/mentor.md](docs/mentor.md).
- **Codex model choice.** `letscode codex` routes lookups to Luna, everyday coding to Sol and complex work to Astra. Once Astra has the conversation loaded, it stays on Astra for up to an hour to preserve the prompt cache. See [Codex routing and helpers](docs/codex.md).

Plain `claude` and `codex` keep their usual model settings. Codex routing uses the experimental app server interface and can only change the model between answers. Choose `/model` to take over or use `LETSCODE_NO_ROUTER=1 letscode codex` to skip the relay.

```
┌──────────────────────────────┬──────────────────────────────────┐
│                              │ you@pc:~/project$                │
│                              │                                  │
│                              ├──────────────────────────────────┤
│                              │ ◆ Claude               ● Working │
│  Claude chat                 │ ╭─ 5-HOUR LIMIT ─ resets 14:30 ─╮│
│                              │ │ ━━━━━━━────────────  34% used ││
│                              │ ╰───────────────────────────────╯│
│                              │ ╭─ MODELS ───────── 54k tokens ─╮│
│                              │ │ ● Opus 5.6    main        42k ││
│                              │ │ ● Sonnet 5.6  helper      12k ││
│                              │ │ ○ Haiku 5.5               300 ││
│                              │ ╰───────────────────────────────╯│
└──────────────────────────────┴──────────────────────────────────┘
```

### Supported systems

| | Windows (WSL 2) | Linux | macOS |
|---|:---:|:---:|:---:|
| Automatic model choice, helpers, `/hud` | ✅ | ✅ | ✅ |
| Engineering mentor | ✅ | ✅ | ✅ |
| Boot screen | ✅ | ✅ | ✅ |
| Three-part window with the live model list | ✅ | – | – |

On Linux and macOS, both commands run in your current terminal. Windows without WSL is not supported.

## Install

You need:

- [Claude Code](https://code.claude.com/docs/en/setup) 2.1.357 or later, signed in, with access to Haiku, Sonnet and Opus
- `git`, `bash` and Python 3.9 or later

### Windows

letscode runs inside WSL and opens its windows in Windows Terminal.

1. In **PowerShell as administrator**, install WSL, then restart your PC. Skip this if you already have it.

   ```powershell
   wsl --install
   ```

2. Install [Windows Terminal](https://aka.ms/terminal) if you don't have it. Windows 11 includes it.
3. Open your Linux distribution (for example Ubuntu) and run:

   ```bash
   sudo apt update && sudo apt install -y git curl python3
   curl -fsSL https://claude.ai/install.sh | bash
   ```

4. Open a new Linux terminal, run `claude` once to sign in, and quit it. Then:

   ```bash
   git clone https://github.com/mtechraw/ccode-setup.git
   cd ccode-setup
   ./install.sh
   ```

5. Restart Windows Terminal, open your Linux distribution, and run `letscode claude`.

### Linux

1. Install the tools. On Debian or Ubuntu:

   ```bash
   sudo apt update && sudo apt install -y git curl python3
   ```

   On Fedora use `sudo dnf install git curl python3`, and on Arch `sudo pacman -S git curl python`.

2. Install Claude Code, then run `claude` once to sign in:

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```

3. Install letscode:

   ```bash
   git clone https://github.com/mtechraw/ccode-setup.git
   cd ccode-setup
   ./install.sh
   ```

4. Open a new terminal and run `letscode claude`.

### macOS

1. Install Apple's command line tools, which include `git` and Python 3:

   ```bash
   xcode-select --install
   ```

2. Install Claude Code, then run `claude` once to sign in:

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```

3. Install letscode:

   ```bash
   git clone https://github.com/mtechraw/ccode-setup.git
   cd ccode-setup
   ./install.sh
   ```

4. If the installer says `~/.local/bin` is not on your PATH, add it:

   ```bash
   echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
   ```

5. Open a new terminal and run `letscode claude`.

### What the installer changes

| Change | Where |
|---|---|
| Adds this repository as a plugin marketplace and installs both plugins | Claude Code's user settings |
| Installs the [agent-skills](https://github.com/addyosmani/agent-skills) and superpowers skill packs | Claude Code's user settings; they also work in plain `claude` |
| Adds one read-only permission for the mentor's own files | `~/.claude/settings.json` (backup: `settings.json.bak-ccode`) |
| Installs the `letscode` command | `~/.local/bin/letscode`, with its parts in `~/.local/share/letscode` |
| Removes the separate commands of earlier versions (`ccode`, `ccode-boot`, `ccode-models`, `letscode-hud`) | `~/.local/bin`; a different program with the same name is left alone |
| Installs FiraCode Nerd Font | your user fonts; no administrator rights needed |
| Sets up the mentor for Codex, if Codex is installed | `~/.agents/skills` and `~/.codex` |
| On WSL, adds Windows Terminal profiles, and sets white-on-black colors and the font for your Linux profile | a separate Terminal fragment; your Terminal `settings.json` is not edited |

You can run it again safely. Options:

| Option | Effect |
|---|---|
| `--skip-codex` | Doesn't set up the mentor and the Terminal profile for Codex |
| `--skip-skills` | Doesn't install the two skill packs |
| `--skip-plugins` | Installs only the `letscode` command, font and Terminal profiles |
| `--local` | Loads the plugins from the cloned folder instead of GitHub |

<details>
<summary><b>Install only the plugins, by hand</b></summary>

In Claude Code:

```
/plugin marketplace add mtechraw/ccode-setup
/plugin install ccode-hud@ccode-setup
/plugin install engineering-mentor@ccode-setup
```

Install just one of them if that's all you want. `ccode-hud` only works in sessions started with `letscode claude`; run `./install.sh --skip-plugins` to add that command.

To offer the plugins to everyone who opens a shared project, merge [`extras/team-project-settings.json`](extras/team-project-settings.json) into its `.claude/settings.json`.

</details>

## Usage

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
```

Run `letscode` without arguments for help. These commands work in a Claude chat.

| Command | What it does |
|---|---|
| `/route` | Shows the current model choice |
| `/route haiku`, `/route sonnet`, `/route opus` | Uses that model for every question |
| `/route auto` | Lets letscode choose again |
| `/hud` | Opens or closes the dashboard |
| `/engineering-mentor` | Starts a mentor task; `/engineering-mentor off` ends it |

### The window on Windows

- **Terminal:** a normal shell in the same folder. It stays open when the chat ends; close it with `exit`.
- **Model list:** the model on the chat (`main`) and on helpers (`sub`), what each has used in this session, and why the model was picked. It closes with the chat. The 5h limit is one figure for your whole account, because Claude Code doesn't report it per model.

Your folder and arguments carry over to the new window. Environment variables set only in that shell don't; use `CCODE_NO_PANES=1` when you need them.

### Settings

| Variable | Effect |
|---|---|
| `CCODE_NO_PANES=1` | Stays in the current terminal, without side panes |
| `CCODE_NO_BOOT=1` | Skips the boot screen (any key also skips it) |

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

Haiku rates each question you type, usually in under a second:

| Your message | Model |
|---|---|
| A quick question, a lookup, one simple command | Haiku |
| Everyday coding: a small change, explaining or debugging one file | Sonnet, or Opus if Opus already has this chat loaded (switching would cost more) |
| A new feature, a design, a hard bug, work across many files | Opus |
| "yes" or "go on" | Opus after a plan, otherwise the model already working |
| A slash command, or no rating within 3 seconds | Opus |

- If a question turns out harder than it looked, the model hands over to a stronger one during the turn.
- In a chat over 90,000 tokens the model never moves down, because loading the chat into another model costs more than it saves.
- For independent parts of a task, up to three helpers run at once: `quick` (Haiku), `builder` (Sonnet) and `expert` (Opus).
- During a mentor task the choice is off, and your own `/model` answers.

**Privacy and cost:** a rating sends the start and end of your question and the end of the last answer to Haiku, through your own Claude account. It counts toward your usage. The project has no telemetry, and the model list is a private file in `~/.local/state/ccode` that never contains your messages.

## Update

```bash
cd ccode-setup
git pull
./install.sh
```

Then close open Claude windows and run `letscode claude` again. They keep the old version until you do.

## Troubleshooting

| Problem | Fix |
|---|---|
| `letscode: command not found` | Add `export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc` (or `~/.zshrc`) and open a new terminal. |
| The model list says there's no data | Run `claude plugin update ccode-hud@ccode-setup`, close the window and run `letscode claude` again. |
| `ccode: command not found` | It was replaced by `letscode claude`. |
| "No Windows Terminal here" | Expected on Linux, on macOS and over SSH. Set `CCODE_NO_PANES=1` to hide the message. |
| Symbols look wrong | Choose **FiraCode Nerd Font** in your terminal's settings. |

## Uninstall

```bash
claude plugin uninstall ccode-hud@ccode-setup
claude plugin uninstall engineering-mentor@ccode-setup
claude plugin marketplace remove ccode-setup
# the skill packs, if you don't want to keep them:
claude plugin uninstall agent-skills@addy-agent-skills
claude plugin uninstall superpowers@anthropic-plugin-directory
rm -f ~/.local/bin/letscode
rm -rf ~/.local/share/letscode ~/.local/state/ccode
```

On Windows, also delete the folder `%LOCALAPPDATA%\Microsoft\Windows Terminal\Fragments\ccode`. For Codex, see [docs/codex.md](docs/codex.md#uninstall).

## Development

```
extras/                      letscode and its parts, boot screen, model list and their tests
plugins/ccode-hud/           model choice, helpers and dashboard (TypeScript)
plugins/engineering-mentor/  mentor skill, rules and gate hook
install.sh                   the installer
```

Run the tests:

```bash
claude plugin test plugins/ccode-hud
python3 -I extras/tests/test_ccode.py
python3 -I extras/tests/test_boot.py
python3 -I extras/tests/test_letscode.py
python3 -I extras/tests/test_codex_router.py
python3 -I extras/tests/test_codex_relay.py
python3 -I extras/tests/test_ccode_models.py
python3 -I extras/tests/test_install.py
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
