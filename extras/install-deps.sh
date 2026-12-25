# shellcheck shell=bash
# System packages and native AI clients, sourced by install.sh before plugin setup.
has() { command -v "$1" >/dev/null 2>&1; }

python_ready() {
  python3 -I -c 'import curses, sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1
}

# Download completely before running a vendor installer. Keep stdin for prompts.
vendor_install() (
  local shell=$1 url=$2 variable=$3 script expected actual
  expected=${!variable:-}
  if [[ ! $expected =~ ^[0-9a-f]{64}$ ]]; then
    warn "Install the dependency separately or set $variable to a reviewed SHA-256 for $url."
    return 1
  fi
  script=$(mktemp) || return 1
  trap 'rm -f -- "$script"' EXIT
  curl -q -fsSL --proto '=https' --proto-redir '=https' "$url" > "$script" || return 1
  if has sha256sum; then
    actual=$(sha256sum < "$script") || return 1
  else
    actual=$(shasum -a 256 < "$script") || return 1
  fi
  if [[ ${actual%% *} != "$expected" || ! -s $script ]]; then
    warn "Installer verification failed for $url"
    return 1
  fi
  "$shell" -c "$(cat "$script")"
)

as_admin() {
  if (( EUID == 0 )); then
    "$@"
  elif has sudo; then
    sudo "$@"
  else
    warn "Administrator access is required. Run as an administrator: $*"
    return 1
  fi
}

install_packages() {
  local manager=$1
  shift
  case $manager in
    brew) brew install "$@" ;;
    apt-get)
      as_admin apt-get update
      as_admin apt-get install -y "$@" ;;
    dnf) as_admin dnf install -y "$@" ;;
    pacman) as_admin pacman -S --needed --noconfirm "$@" ;;
    *) warn "Install these packages and rerun ./install.sh: $*"; return 1 ;;
  esac
}

install_homebrew() {
  if ! has curl; then
    warn "Restore macOS /usr/bin/curl to download Homebrew."
    return 1
  fi
  vendor_install /bin/bash https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh LETSCODE_HOMEBREW_SHA256
}

system_tools() {
  local manager=unknown python=python3 terminal=ncurses tool
  local required=(git tput) missing=() packages=()
  if ! $skip_plugins || ! $skip_codex; then
    required+=(curl)
  fi
  if ! $skip_codex && ! has codex; then
    required+=(tar gzip)
  fi
  if [[ $(uname) == Darwin ]]; then
    manager=brew
    python=python
    if ! $skip_plugins || ! $skip_codex; then required+=(tmux); fi
    if ! has brew; then export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"; fi
    # On a fresh Mac, Homebrew also sets up Apple's developer tools.
    if ! has brew && ! xcode-select -p >/dev/null 2>&1; then
      install_homebrew
    fi
  elif has apt-get; then
    manager=apt-get
    terminal=ncurses-bin
  elif has dnf; then
    manager=dnf
  elif has pacman; then
    manager=pacman
    python=python
  fi

  for tool in "${required[@]}"; do
    has "$tool" && continue
    if [[ $tool == tput ]]; then tool=$terminal; fi
    packages+=("$tool")
  done
  if ! python_ready; then packages+=("$python"); fi
  if [[ $manager != brew ]] && ! has sha256sum; then packages+=(coreutils); fi
  if (( ${#packages[@]} )); then
    if [[ $manager == brew ]] && ! has brew; then
      install_homebrew
    fi
    install_packages "$manager" "${packages[@]}"
    hash -r
  fi
  for tool in "${required[@]}"; do
    if ! has "$tool"; then missing+=("$tool"); fi
  done
  if ! python_ready; then missing+=("Python 3.9+ with curses"); fi
  if (( ${#missing[@]} )); then
    warn "Still missing: ${missing[*]}. Check PATH and rerun ./install.sh."
    return 1
  fi
  ok "System tools ready"
}

install_client() {
  local name=$1 shell=$2 url=$3
  if has "$name"; then
    ok "Found $name at $(command -v "$name")"
    return
  fi
  printf '    Installing %s\n' "$name"
  if ! vendor_install "$shell" "$url" "$4" || ! "$name" --version; then
    warn "Could not install $name. Check the error above and rerun ./install.sh."
    return 1
  fi
  ok "Installed $name"
}
