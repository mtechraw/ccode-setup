#!/usr/bin/env bash
# One-shot installer for the letscode-cli setup: Claude Code plugins (mentor skill, rules and gate; HUD), the `letscode` command,
# the rotating aicode logo, FiraCode Nerd Font, and dedicated Windows Terminal profiles on WSL.
# For Codex: `letscode codex` and the engineering-mentor skill, rules and gate hook.
#   --dry-run       preview setup without making changes
#   --local-only    install bundled launcher and appearance only, no downloads
# Safe to re-run. Usage: ./install.sh [--local] [--skip-skills] [--skip-plugins] [--skip-codex]
#   --local         use this folder as the plugin marketplace instead of github.com/mtechraw/letscode-cli, also if that is already added
#   --skip-skills   don't add the coding skill packs (agent-skills, superpowers)
#   --skip-plugins  skip Claude Code, plugins and mentor integration
#   --skip-codex    skip Codex CLI, its mentor and Terminal profile
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MARKETPLACE="letscode-cli"
PROFILE_NAME="Claude Code"
CODEX_PROFILE_NAME="Codex"

use_local=false
skip_plugins=false
skip_codex=false
skip_skills=false
dry_run=false
local_only=false
for arg in "$@"; do
  case "$arg" in
    --dry-run) dry_run=true ;;
    --local-only) local_only=true; skip_plugins=true; skip_codex=true ;;
    --local) use_local=true ;;
    --skip-plugins) skip_plugins=true ;;
    --skip-skills) skip_skills=true ;;
    --skip-codex) skip_codex=true ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

if $dry_run; then
  printf 'Install launchers, fonts and terminal appearance for %s\n' "$HOME"
  if ! $local_only; then echo 'Check and install missing system packages'; fi
  if ! $skip_plugins; then
    echo 'Check Claude Code and configure plugins and read permission'
    if ! $skip_skills; then echo 'Install additional skill packs'; fi
  fi
  if ! $skip_codex; then echo 'Check Codex CLI and configure integration when plugins are enabled'; fi
  exit 0
fi

# Count completed operations. External installers don't report download percentages.
live=false
if [[ -t 1 && -t 2 && ${TERM:-dumb} != dumb ]]; then live=true; fi
accent='' green='' amber='' reset=''
if $live && [[ -z ${NO_COLOR:-} ]]; then
  accent=$'\033[1;36m'
  green=$'\033[1;32m'
  amber=$'\033[1;33m'
  reset=$'\033[0m'
fi

stage=0
stages=4  # dependencies, launcher, fonts, terminal
if ! $skip_plugins; then
  stages=$((stages + 4))  # marketplace, two plugins, read permission
  if ! $skip_skills; then stages=$((stages + 2)); fi
  if ! $skip_codex; then stages=$((stages + 1)); fi
fi
warnings=0
title=''
spinner_pid=''
started=$SECONDS
printf '\n  %s>_ letscode-cli%s   /   setup\n' "$accent" "$reset"

stop_spinner() {
  if [[ -n $spinner_pid ]]; then
    kill "$spinner_pid" 2>/dev/null || true
    wait "$spinner_pid" 2>/dev/null || true
    spinner_pid=''
  fi
}

on_exit() {
  local status=$?
  stop_spinner
  if (( status != 0 )); then
    if $live; then printf '\r\033[K' >&2; fi
    printf '\n  %s! Setup stopped%s  %s (exit %s)\n' "$amber" "$reset" "$title" "$status" >&2
  fi
}
trap on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

step() {
  finish
  stage_warnings=$warnings
  title=$1
  units=${2:-1}
  completed=0
  stage=$((stage + 1))
  printf '\n  %s%02d/%02d%s  %s\n' "$accent" "$stage" "$stages" "$reset" "$title"
}

bar() {
  $live || return 0
  local width=20 label=$1 color=${2:-$green} filled space
  if (( ${COLUMNS:-80} < 60 )); then width=10; fi
  space=$(( ${COLUMNS:-80} - width - 14 ))
  if (( space < 1 )); then return 0; fi
  filled=$((completed * width / units))
  local solid='━━━━━━━━━━━━━━━━━━━━' track='────────────────────' remaining marker
  remaining=${track:filled:width-filled}
  # A moving dot indicates activity without advancing the completed count.
  if [[ -n ${3:-} ]] && (( filled < width )); then
    marker=$(( $3 % (width - filled) ))
    remaining="${remaining:0:marker}${color}●${reset}${remaining:marker+1}"
  fi
  printf '\r\033[K      %s%s%s%s %2d/%-2d %s%s%s' "$color" "${solid:0:filled}" "$reset" "$remaining" "$completed" "$units" "$color" "${label:0:space}" "$reset"
}

advance() {
  completed=$((completed + 1))
  bar "$1"
}

finish() {
  if ! $live || (( stage == 0 )); then return 0; fi
  local color=$green label='✓ Done'
  if (( warnings > stage_warnings )); then
    color=$amber
    label='! Check above'
  fi
  completed=$units
  bar "$label" "$color"
  printf '\n'
}

warn() {
  warnings=$((warnings + 1))
  if $live; then printf '\r\033[K' >&2; fi
  printf '    %s!%s %s\n' "$amber" "$reset" "$*" >&2
}
ok() {
  if $live; then printf '\r\033[K'; fi
  printf '    %s✓%s %s\n' "$green" "$reset" "$*"
}

# Animate only silent commands. Keep interactive prompts in the foreground.
quiet_task() {
  local label=$1 status=0 frame tick=0
  shift
  if $live; then
    (
      while :; do
        for frame in '⠋' '⠙' '⠹' '⠸' '⠼' '⠴' '⠦' '⠧' '⠇' '⠏'; do
          bar "$frame $label" "$green" "$tick"
          tick=$((tick + 1))
          sleep 0.12
        done
      done
    ) &
    spinner_pid=$!
  fi
  "$@" >/dev/null 2>&1 || status=$?
  stop_spinner
  if $live; then printf '\r\033[K'; fi
  return "$status"
}

is_wsl=false
if [ -n "${WSL_DISTRO_NAME:-}" ] && command -v cmd.exe >/dev/null 2>&1; then is_wsl=true; fi

# ---------------------------------------------------------------- prerequisites
step "System tools and command-line clients"
source "$REPO_DIR/extras/install-deps.sh"
original_path=$PATH
export PATH="$PATH:$HOME/.local/bin"
if $local_only; then
  has git && has tput && python_ready || { warn "Install Git, tput and Python 3.9+ with curses first."; exit 1; }
else
  system_tools
fi
if ! $skip_plugins; then
  install_client claude bash https://claude.ai/install.sh LETSCODE_CLAUDE_SHA256
fi
if ! $skip_codex; then
  install_client codex sh https://chatgpt.com/codex/install.sh LETSCODE_CODEX_SHA256
fi

# ---------------------------------------------------------------- plugins
if ! $skip_plugins; then
  step "Claude Code marketplace"
  source_mode=auto
  if $use_local; then source_mode=local; fi
  python3 -I "$REPO_DIR/extras/marketplace.py" "$source_mode"
  ok "registered $MARKETPLACE"
  for p in engineering-mentor letscode-cli-hud; do
    step "Claude plugin · $p" 2
    claude plugin install "$p@$MARKETPLACE" && ok "installed $p" || warn "could not install $p (already installed?)"
    # An installed plugin keeps its version until it is updated, and the launcher needs the matching one.
    advance "Checking version"
    quiet_task "Checking for updates" claude plugin update "$p@$MARKETPLACE" || warn "could not update $p; run: claude plugin update $p@$MARKETPLACE"
  done
  python3 -I "$REPO_DIR/extras/marketplace.py" retire || warn "Check for duplicate LetsCode plugins in /plugin."
fi

# ---------------------------------------------------------------- coding skills
# Review, debugging, testing, security and more, from their own projects, so they stay up to date there.
if ! $skip_plugins && ! $skip_skills; then
  for p in agent-skills@addy-agent-skills superpowers@anthropic-plugin-directory; do
    if [[ $p == agent-skills@* ]]; then
      step "Coding skills · ${p%@*}" 2
      quiet_task "Connecting marketplace" claude plugin marketplace add addyosmani/agent-skills || true
      advance "Marketplace checked"
    else
      step "Coding skills · ${p%@*}"
    fi
    if quiet_task "Installing ${p%@*}" claude plugin install "$p"; then
      ok "installed ${p%@*}"
    else
      warn "could not install ${p%@*}; try later: claude plugin install $p"
    fi
  done
fi

$skip_plugins && printf '    Plugins skipped. The Claude model list needs letscode-cli-hud 0.5.0 or later.\n'

# ---------------------------------------------------------------- mentor read permission
# The mentor skill loads its reference files from the plugin folder, which is outside your project, so Claude
# would ask (or, headless, refuse) every time. This adds one read-only rule for that folder to settings.json.
if ! $skip_plugins; then
  step "engineering-mentor read permission"
  python3 -I - <<'PY' && ok "settings.json allows reading the mentor skill's files (backup: settings.json.bak-letscode-cli)" || warn "could not update ~/.claude/settings.json; add the rule from docs/mentor.md by hand"
import json, os, tempfile
from pathlib import Path

def private_write(target, data):
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(target), delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.close()
            os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)

path = os.path.expanduser("~/.claude/settings.json")
rule = "Read(~/.claude/plugins/cache/letscode-cli/engineering-mentor/**)"
settings = json.load(open(path)) if os.path.exists(path) else {}
allow = settings.setdefault("permissions", {}).setdefault("allow", [])
if rule not in allow:
    if os.path.exists(path):
        private_write(path + ".bak-letscode-cli", Path(path).read_bytes())
    allow.append(rule)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    private_write(path, json.dumps(settings, indent=2).encode())
PY
fi

# ---------------------------------------------------------------- launcher
commands=(letscode letscode-hud letscode-cli letscode-cli-boot letscode-cli-models)
modules=(codex_relay.py codex_router.py team.py board.py terminal_view.py macos-panes.sh)
step "letscode launcher" "$(( ${#commands[@]} + ${#modules[@]} + 1 ))"
lib="$HOME/.local/share/letscode"
mkdir -p "$HOME/.local/bin" "$lib"
state_dir="$HOME/.local/state/letscode-cli"
if [[ -L $state_dir ]]; then echo "Refusing linked dashboard state directory" >&2; exit 1; fi
mkdir -p "$state_dir"
chmod 700 "$state_dir"
for f in "${commands[@]}"; do
  install -m 755 "$REPO_DIR/extras/$f" "$lib/$f"
  advance "$f"
done
for f in "${modules[@]}"; do
  install -m 644 "$REPO_DIR/extras/$f" "$lib/$f"
  advance "$f"
done
# letscode is the only command. Its parts stay in $lib, out of PATH; earlier versions put them in ~/.local/bin.
for old in letscode-cli letscode-cli-boot letscode-cli-models letscode-hud; do
  file="$HOME/.local/bin/$old"
  if [ -f "$file" ] && grep -qE 'LETSCODE_CLI_|letscode-cli-hud|letscode-cli-boot|letscode pane' "$file"; then
    rm -f "$file"
    ok "removed the old command $old"
  fi
done
target="$HOME/.local/bin/letscode"
if [ -f "$target" ] && [ ! -L "$target" ] && ! grep -q 'letscode-cli-boot' "$target"; then
  cp "$target" "$target.bak"
  ok "backed up your existing letscode to $target.bak"
fi
rm -f "$target"
ln -s "$lib/letscode" "$target"
ok "installed $target"
case ":$original_path:" in
  *":$HOME/.local/bin:"*) ;;
  *) warn 'Add this to your shell profile (~/.zshrc or ~/.bashrc): export PATH="$HOME/.local/bin:$PATH"' ;;
esac

# ---------------------------------------------------------------- Codex mentor
# Codex has no plugin for this, so the skill goes to ~/.agents/skills and the rules and gate to ~/.codex/hooks.json.
codex_mentor=false
if ! $skip_codex && ! $skip_plugins; then
  step "engineering-mentor for Codex"
  if command -v codex >/dev/null 2>&1 || [ -d "${CODEX_HOME:-$HOME/.codex}" ]; then
    if out="$(python3 -I "$REPO_DIR/plugins/engineering-mentor/codex/install-codex-mentor.py" "$REPO_DIR/plugins/engineering-mentor")"; then
      while IFS= read -r line; do ok "$line"; done <<< "$out"
      codex_mentor=true
    else
      warn "could not install the Codex mentor (is ~/.codex/hooks.json valid JSON?)"
    fi
  else
    warn "Codex is not installed; skipped. Re-run this script after installing it."
  fi
fi

# ---------------------------------------------------------------- fonts
fonts=("$REPO_DIR"/assets/fonts/*.ttf)
font_units=${#fonts[@]}
refresh_cache=false
if ! $is_wsl && [[ $(uname) != Darwin ]] && command -v fc-cache >/dev/null 2>&1; then
  refresh_cache=true
  font_units=$((font_units + 1))
fi
step "FiraCode Nerd Font" "$font_units"
if $is_wsl; then
  win_localappdata="$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null | tr -d '\r')"
  font_dir="$(wslpath "$win_localappdata")/Microsoft/Windows/Fonts"
  mkdir -p "$font_dir"
  for ttf in "${fonts[@]}"; do
    file="$(basename "$ttf")"
    style="${file#FiraCodeNerdFont-}"; style="${style%.ttf}"
    cmp -s "$ttf" "$font_dir/$file" || cp "$ttf" "$font_dir/$file"  # in-use fonts are locked; skip identical ones
    reg.exe add 'HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts' \
      /v "FiraCode Nerd Font $style (TrueType)" /t REG_SZ \
      /d "$win_localappdata\\Microsoft\\Windows\\Fonts\\$file" /f >/dev/null
    advance "$style"
  done
  ok "installed for your Windows user (no admin needed)"
else
  font_dir="$HOME/.local/share/fonts"
  if [[ $(uname) == Darwin ]]; then font_dir="$HOME/Library/Fonts"; fi
  mkdir -p "$font_dir"
  for ttf in "${fonts[@]}"; do
    cp "$ttf" "$font_dir/"
    advance "${ttf##*/}"
  done
  if $refresh_cache; then
    quiet_task "Refreshing font cache" fc-cache -f || warn "Could not refresh fonts. Run fc-cache -f to retry."
  fi
  ok "installed to $font_dir"
fi

# ---------------------------------------------------------------- Windows Terminal profile
if $is_wsl; then
  step "Windows Terminal profiles" 3
  # Share one appearance across LetsCode panes without overriding the regular WSL profile.
  appearance='      "font": { "face": "FiraCode Nerd Font" },
      "colorScheme": "LetsCode Charcoal",
      "backgroundImageOpacity": 0,
      "opacity": 100,
      "useAcrylic": false'
  codex_profile=""
  if ! $skip_codex; then
    codex_profile="$(cat <<EOF
,
    {
      "name": "$CODEX_PROFILE_NAME",
      "commandline": "wsl.exe -d $WSL_DISTRO_NAME --cd ~ -- bash -lic \"LETSCODE_CLI_WT_PROFILE=1 ~/.local/bin/letscode codex; exec bash\"",
      "icon": "⚡",
$appearance
    },
    {
      "guid": "{ec148e17-6952-41a3-832b-d903355a0a9c}",
      "name": "Codex Sidebar",
$appearance
    }
EOF
)"
  fi

  # A fragment adds the profiles without touching the user's settings.json.
  frag_dir="$(wslpath "$win_localappdata")/Microsoft/Windows Terminal/Fragments/letscode-cli"
  mkdir -p "$frag_dir"
  advance "Profile folder ready"
  cat > "$frag_dir/letscode-cli.json" <<EOF
{
  "schemes": [
    {
      "name": "LetsCode Charcoal",
      "background": "#181818",
      "foreground": "#C6D9F1",
      "cursorColor": "#72F2C2",
      "selectionBackground": "#374E68",
      "black": "#181818",   "brightBlack": "#939FB1",
      "red": "#FF818D",     "brightRed": "#FFA2AA",
      "green": "#63DE95",   "brightGreen": "#80F5A6",
      "yellow": "#F6C76B",  "brightYellow": "#FFE296",
      "blue": "#79B8FF",    "brightBlue": "#A1CFFF",
      "purple": "#BC9AFF",  "brightPurple": "#DBB8FF",
      "cyan": "#59DAD9",    "brightCyan": "#89F5EB",
      "white": "#C6D9F1",   "brightWhite": "#E7F1FF"
    }
  ],
  "profiles": [
    {
      "name": "$PROFILE_NAME",
      "commandline": "wsl.exe -d $WSL_DISTRO_NAME --cd ~ -- bash -lic \"LETSCODE_CLI_WT_PROFILE=1 ~/.local/bin/letscode claude; exec bash\"",
      "icon": "🤖",
$appearance
    },
    {
      "guid": "{6f0a2c1e-7d43-4b58-9a86-2f1c5e0b7a94}",
      "name": "letscode Side",
      "commandline": "wsl.exe -d $WSL_DISTRO_NAME --cd ~",
      "icon": "🤖",
$appearance
    }$codex_profile
  ]
}
EOF
  advance "Applied charcoal theme"
  # Retire an earlier fragment only when it owns our sidebar and launches our command.
  for previous in "$frag_dir"/../*/*.json; do
    [[ -f "$previous" && ! "$previous" -ef "$frag_dir/letscode-cli.json" ]] || continue
    if grep -Fq '{6f0a2c1e-7d43-4b58-9a86-2f1c5e0b7a94}' "$previous" &&
       grep -Fq '~/.local/bin/letscode claude' "$previous"; then
      mv -n "$previous" "$previous.bak"
    fi
  done
  ok "added profile (restart Windows Terminal to see it)"
  if [ -n "$codex_profile" ]; then ok "added the \"$CODEX_PROFILE_NAME\" profile (runs letscode codex)"; fi
else
  step "Terminal background"
  printf '    %s\n' "Set your terminal to FiraCode Nerd Font with pale blue (#C6D9F1) text on dark charcoal (#181818)."
fi

finish
elapsed=$((SECONDS - started))
if (( warnings )); then
  printf '\n  %s! Setup finished with %d warning(s)%s  ·  %ds\n' "$amber" "$warnings" "$reset" "$elapsed"
else
  printf '\n  %s✓ LetsCode ready%s  ·  %d steps in %ds\n' "$green" "$reset" "$stage" "$elapsed"
fi
if ! $skip_plugins; then
  echo "    Restart your terminal, run letscode claude and sign in if prompted."
fi
if ! $skip_codex; then
  echo "    For Codex run letscode codex and sign in if prompted."
  echo "    To reopen a saved conversation:  letscode codex resume --all"
  if $is_wsl; then echo "    It opens the Codex window and its project sidebar."; fi
  if $codex_mentor; then
    echo "    First time in Codex: type /hooks and trust the three engineering-mentor hooks, or the gate stays off."
  fi
fi
if $skip_plugins && $skip_codex; then echo "    Run letscode activity in a Git repository."; fi
