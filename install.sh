#!/usr/bin/env bash
# One-shot installer for the ccode setup: Claude Code plugins (mentor skill, rules and gate; HUD), the `ccode` launcher,
# a 5-second boot screen, FiraCode Nerd Font, and (on WSL) a "Claude Code" Windows Terminal profile with white text on black,
# also applied to your WSL distro's own profile. On Windows Terminal, ccode opens a window with a terminal and a model list beside the chat.
# For Codex: the `letscode` launcher (same boot screen) and the engineering-mentor skill, rules and gate hook.
# Safe to re-run. Usage: ./install.sh [--local] [--skip-skills] [--skip-plugins] [--skip-codex]
#   --local         use this folder as the plugin marketplace instead of github.com/mtechraw/ccode-setup, also if that is already added
#   --skip-skills   don't add the coding skill packs (agent-skills, superpowers)
#   --skip-plugins  only install the launchers, font and terminal profiles
#   --skip-codex    leave Codex alone (no letscode, no Codex mentor)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GITHUB_REPO="mtechraw/ccode-setup"
MARKETPLACE="ccode-setup"
PROFILE_NAME="Claude Code"
CODEX_PROFILE_NAME="Codex"
GIF_NAME="ai-chip-flow.gif"

use_local=false
skip_plugins=false
skip_codex=false
skip_skills=false
for arg in "$@"; do
  case "$arg" in
    --local) use_local=true ;;
    --skip-plugins) skip_plugins=true ;;
    --skip-skills) skip_skills=true ;;
    --skip-codex) skip_codex=true ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

step() { printf '\n==> %s\n' "$*"; }
warn() { printf '    ! %s\n' "$*" >&2; }
ok()   { printf '    ✓ %s\n' "$*"; }

is_wsl=false
if [ -n "${WSL_DISTRO_NAME:-}" ] && command -v cmd.exe >/dev/null 2>&1; then is_wsl=true; fi

# ---------------------------------------------------------------- plugins
if ! $skip_plugins; then
  step "Claude Code plugins"
  if ! command -v claude >/dev/null 2>&1; then
    warn "claude is not on PATH. Install Claude Code first, then re-run this script."
    exit 1
  fi
  if $use_local; then
    # Adding it again under the same name also switches a marketplace that came from GitHub.
    claude plugin marketplace add "$REPO_DIR"
    ok "plugins now come from $REPO_DIR (to go back: claude plugin marketplace add $GITHUB_REPO --sparse .claude-plugin plugins)"
  elif claude plugin marketplace list 2>/dev/null | grep -q "$MARKETPLACE"; then
    if claude plugin marketplace update "$MARKETPLACE" >/dev/null 2>&1; then
      ok "marketplace $MARKETPLACE already added (refreshed)"
    else
      warn "could not refresh marketplace $MARKETPLACE, so the plugins may stay on an old version; run: claude plugin marketplace update $MARKETPLACE"
    fi
  elif claude plugin marketplace add "$GITHUB_REPO" --sparse .claude-plugin plugins; then
    ok "added marketplace from github.com/$GITHUB_REPO"
  else
    warn "could not add from GitHub, using this folder instead (updates won't arrive automatically)"
    claude plugin marketplace add "$REPO_DIR"
    ok "added marketplace from $REPO_DIR"
  fi
  for p in engineering-mentor ccode-hud; do
    claude plugin install "$p@$MARKETPLACE" && ok "installed $p" || warn "could not install $p (already installed?)"
    # An installed plugin keeps its version until it is updated, and the launcher needs the matching one.
    claude plugin update "$p@$MARKETPLACE" >/dev/null 2>&1 || warn "could not update $p; run: claude plugin update $p@$MARKETPLACE"
  done
fi

# ---------------------------------------------------------------- coding skills
# Review, debugging, testing, security and more, from their own projects, so they stay up to date there.
if ! $skip_plugins && ! $skip_skills; then
  step "Coding skills"
  claude plugin marketplace add addyosmani/agent-skills >/dev/null 2>&1 || true
  for p in agent-skills@addy-agent-skills superpowers@anthropic-plugin-directory; do
    if claude plugin install "$p" >/dev/null 2>&1; then
      ok "installed ${p%@*}"
    else
      warn "could not install ${p%@*}; try later: claude plugin install $p"
    fi
  done
fi

$skip_plugins && warn "plugins skipped: the model list in ccode needs the ccode-hud plugin 0.5.0 or later"

# ---------------------------------------------------------------- mentor read permission
# The mentor skill loads its reference files from the plugin folder, which is outside your project, so Claude
# would ask (or, headless, refuse) every time. This adds one read-only rule for that folder to settings.json.
if ! $skip_plugins; then
  step "engineering-mentor read permission"
  python3 - <<'PY' && ok "settings.json allows reading the mentor skill's files (backup: settings.json.bak-ccode)" || warn "could not update ~/.claude/settings.json; add the rule from docs/mentor.md by hand"
import json, os, shutil
path = os.path.expanduser("~/.claude/settings.json")
rule = "Read(~/.claude/plugins/cache/ccode-setup/engineering-mentor/**)"
settings = json.load(open(path)) if os.path.exists(path) else {}
allow = settings.setdefault("permissions", {}).setdefault("allow", [])
if rule not in allow:
    if os.path.exists(path):
        shutil.copy(path, path + ".bak-ccode")
    allow.append(rule)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(settings, f, indent=2)
    os.replace(tmp, path)
PY
fi

# ---------------------------------------------------------------- launcher
step "ccode launcher"
mkdir -p "$HOME/.local/bin"
target="$HOME/.local/bin/ccode"
if [ -f "$target" ] && ! cmp -s "$target" "$REPO_DIR/extras/ccode"; then
  cp "$target" "$target.bak"
  ok "backed up your existing ccode to $target.bak"
fi
install -m 755 "$REPO_DIR/extras/ccode" "$target"
ok "installed $target"
install -m 755 "$REPO_DIR/extras/ccode-boot" "$HOME/.local/bin/ccode-boot"
install -m 755 "$REPO_DIR/extras/ccode-models" "$HOME/.local/bin/ccode-models"
ok "installed ~/.local/bin/ccode-models (the model list beside the chat)"
if ! $skip_codex; then
  if [ -f "$HOME/.local/bin/letscode" ] && ! cmp -s "$HOME/.local/bin/letscode" "$REPO_DIR/extras/letscode"; then
    cp "$HOME/.local/bin/letscode" "$HOME/.local/bin/letscode.bak"
    ok "backed up your existing letscode to ~/.local/bin/letscode.bak"
  fi
  install -m 755 "$REPO_DIR/extras/letscode" "$HOME/.local/bin/letscode"
  install -m 755 "$REPO_DIR/extras/letscode-hud" "$HOME/.local/bin/letscode-hud"
  ok "installed ~/.local/bin/letscode and its project sidebar (Codex)"
  command -v codex >/dev/null 2>&1 || warn "codex is not on PATH yet; letscode needs the Codex CLI"
fi
mkdir -p "$HOME/.local/share/ccode"
[ "$REPO_DIR/assets/background/$GIF_NAME" -ef "$HOME/.local/share/ccode/$GIF_NAME" ] ||
  cp "$REPO_DIR/assets/background/$GIF_NAME" "$HOME/.local/share/ccode/"
ok "installed the ccode-boot screen"
python3 -c 'import PIL' 2>/dev/null || warn "Pillow is missing, so the boot screen shows text only. Fix: sudo apt install python3-pil (Debian, Ubuntu) or python3 -m pip install --user pillow"
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) warn "~/.local/bin is not on PATH. Add this to ~/.bashrc: export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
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
step "FiraCode Nerd Font"
if $is_wsl; then
  win_localappdata="$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null | tr -d '\r')"
  font_dir="$(wslpath "$win_localappdata")/Microsoft/Windows/Fonts"
  mkdir -p "$font_dir"
  for ttf in "$REPO_DIR"/assets/fonts/*.ttf; do
    file="$(basename "$ttf")"
    style="${file#FiraCodeNerdFont-}"; style="${style%.ttf}"
    cmp -s "$ttf" "$font_dir/$file" || cp "$ttf" "$font_dir/$file"  # in-use fonts are locked; skip identical ones
    reg.exe add 'HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts' \
      /v "FiraCode Nerd Font $style (TrueType)" /t REG_SZ \
      /d "$win_localappdata\\Microsoft\\Windows\\Fonts\\$file" /f >/dev/null
  done
  ok "installed for your Windows user (no admin needed)"
elif [ "$(uname)" = "Darwin" ]; then
  cp "$REPO_DIR"/assets/fonts/*.ttf "$HOME/Library/Fonts/"
  ok "installed to ~/Library/Fonts"
else
  mkdir -p "$HOME/.local/share/fonts"
  cp "$REPO_DIR"/assets/fonts/*.ttf "$HOME/.local/share/fonts/"
  command -v fc-cache >/dev/null 2>&1 && fc-cache -f >/dev/null
  ok "installed to ~/.local/share/fonts"
fi

# ---------------------------------------------------------------- Windows Terminal profile
if $is_wsl; then
  step "Windows Terminal profile \"$PROFILE_NAME\""
  # The distro's own WSL profile gets the same font and background, so every pane looks alike.
  # Its GUID is read from Windows Terminal's settings.json (stable or preview).
  distro_guid=""
  for wt_settings in "$(wslpath "$win_localappdata")"/Packages/Microsoft.WindowsTerminal*/LocalState/settings.json; do
    [ -f "$wt_settings" ] || continue
    distro_guid="$(python3 -I - "$wt_settings" "$WSL_DISTRO_NAME" <<'PY'
import re, sys
text = open(sys.argv[1], encoding="utf-8-sig").read()
for block in re.findall(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', text):
    if re.search(r'"name"\s*:\s*"%s"' % re.escape(sys.argv[2]), block) and '"Windows.Terminal.Wsl"' in block:
        m = re.search(r'"guid"\s*:\s*"(\{[0-9a-fA-F-]+\})"', block)
        if m:
            print(m.group(1))
            break
PY
)" || distro_guid=""
    [ -n "$distro_guid" ] && break
  done
  appearance='      "font": { "face": "FiraCode Nerd Font" },
      "background": "#000000",
      "foreground": "#FFFFFF",
      "backgroundImageOpacity": 0,
      "opacity": 100,
      "useAcrylic": false'
  distro_update=""
  if [ -n "$distro_guid" ]; then
    distro_update="$(cat <<EOF
    {
      "updates": "$distro_guid",
$appearance
    },
EOF
)"
  fi

  codex_profile=""
  if ! $skip_codex; then
    codex_profile="$(cat <<EOF
,
    {
      "name": "$CODEX_PROFILE_NAME",
      "commandline": "wsl.exe -d $WSL_DISTRO_NAME --cd ~ -- bash -lic \"CCODE_WT_PROFILE=1 ~/.local/bin/letscode; exec bash\"",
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
  frag_dir="$(wslpath "$win_localappdata")/Microsoft/Windows Terminal/Fragments/ccode"
  mkdir -p "$frag_dir"
  cat > "$frag_dir/ccode.json" <<EOF
{
  "profiles": [
$distro_update
    {
      "name": "$PROFILE_NAME",
      "commandline": "wsl.exe -d $WSL_DISTRO_NAME --cd ~ -- bash -lic \"CCODE_WT_PROFILE=1 ~/.local/bin/ccode; exec bash\"",
      "icon": "🤖",
$appearance
    },
    {
      "guid": "{6f0a2c1e-7d43-4b58-9a86-2f1c5e0b7a94}",
      "name": "ccode Side",
      "commandline": "wsl.exe -d $WSL_DISTRO_NAME --cd ~",
      "icon": "🤖",
$appearance
    }$codex_profile
  ]
}
EOF
  ok "added profile (restart Windows Terminal to see it)"
  if [ -n "$codex_profile" ]; then ok "added the \"$CODEX_PROFILE_NAME\" profile (runs letscode)"; fi
  if [ -n "$distro_guid" ]; then
    ok "\"$WSL_DISTRO_NAME\" profile also gets FiraCode and the background"
  else
    warn "Could not find the \"$WSL_DISTRO_NAME\" profile; only the \"$PROFILE_NAME\" profile has the font and background."
  fi
else
  step "Terminal background"
  warn "Set your terminal to FiraCode Nerd Font with white (#FFFFFF) text on black (#000000)."
fi

step "Done"
echo "    Restart your terminal, then run:  ccode"
echo "    Close ccode windows that are already open; they keep the old plugin until then."
if ! $skip_codex; then
  echo "    For Codex run:  letscode"
  echo "    To reopen a saved conversation:  letscode resume --all"
  if $is_wsl; then echo "    letscode opens the Codex window and its project sidebar."; fi
  if $codex_mentor; then
    echo "    First time in Codex: type /hooks and trust the three engineering-mentor hooks, or the gate stays off."
  fi
fi
