# shellcheck shell=bash
# Sourced by the interactive launchers after they have handled batch commands.
macos_panes() {
  local client=$1 command right
  shift
  if [[ ${LETSCODE_CLI_NO_PANES:-0} == 1 || -n ${SSH_CONNECTION:-} || ${TERM:-dumb} == dumb ]]; then
    return
  fi

  if [[ -z ${TMUX:-} ]]; then
    if ! command -v tmux >/dev/null; then
      export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
    fi
    if ! command -v tmux >/dev/null; then
      echo "letscode: install tmux for side panes (brew install tmux). Continuing in this terminal." >&2
      return
    fi
    # Use a private server so the chat inherits this launch's environment. Quote
    # for Bash, including empty arguments and literal tmux command separators.
    printf -v command ' %q' "$bin_dir/letscode" "$client" "$@"
    if tmux -L "letscode-$$-$RANDOM" -f /dev/null new-session -s letscode -n "$client" \
      /bin/bash -c "export LETSCODE_MAC_SPLIT=1; exec$command "; then
      exit 0
    fi
    echo "letscode: could not start tmux. Continuing in this terminal." >&2
    return
  fi

  # Only split the pane we just created, never a user's existing tmux session.
  [[ ${LETSCODE_MAC_SPLIT:-} == 1 ]] || return
  unset LETSCODE_MAC_SPLIT
  tmux set-option status off \; set-option mouse on \; set-option -s escape-time 10
  if ! right=$(tmux split-window -hd -l 33% -c '#{pane_current_path}' -P -F '#{pane_id}'); then
    echo "letscode: could not split the window. Continuing in this pane." >&2
    return
  fi

  [[ ${LETSCODE_CLI_NO_HUD:-0} != 1 ]] || return
  local -a dashboard
  if [[ $client == claude ]]; then
    run_id="letscode-cli-$$-$RANDOM"
    dashboard=("$bin_dir/letscode-cli-models" "$run_id" "$$")
  else
    [[ ${LETSCODE_NO_ROUTER:-0} != 1 ]] || return
    dashboard=("$bin_dir/letscode-hud" "$$")
  fi
  if [[ ! -x ${dashboard[0]} ]] || ! tmux split-window -vd -t "$right" -l 50% \
    -c '#{pane_current_path}' "${dashboard[@]}"; then
    run_id=
    echo "letscode: could not open the model pane." >&2
  fi
}
