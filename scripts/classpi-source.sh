#!/usr/bin/env bash
# Shared identity check. The initial caller must already trust this checkout.
classpi_stop() { printf 'ClassPi stopped: %s\n' "$*" >&2; return 1; }
classpi_source_guard() {
  local expected="$1" actual dirty
  [[ "$expected" =~ ^[0-9a-f]{40}$ ]] &&
    actual="$(git rev-parse --verify HEAD)" && [[ "$actual" == "$expected" ]] &&
    dirty="$(git status --porcelain=v1 --untracked-files=all)" && [[ -z "$dirty" ]] ||
    { classpi_stop 'Wrong or changed source. Keep your files; ask for the approved version.'; return 1; }
}
classpi_metadata() {
  local dir
  dir="$(git rev-parse --absolute-git-dir)" || return 1
  [[ -d "$dir" && ! -L "$dir" && -O "$dir" ]] ||
    { classpi_stop 'Git metadata is not a private user-owned directory.'; return 1; }
  printf '%s/classpi-approved-source\n' "$dir"
}
classpi_approved_sha() {
  local file expected
  file="$(classpi_metadata)" || return 1
  if [[ -e "$file" || -L "$file" ]]; then
    [[ -f "$file" && ! -L "$file" && -O "$file" && "$(stat -c %a -- "$file")" == 600 ]] ||
      { classpi_stop 'Invalid approval receipt; it was not changed.'; return 1; }
    expected="$(cat -- "$file")" || return 1
    [[ "$expected" =~ ^[0-9a-f]{40}$ ]] ||
      { classpi_stop 'Invalid approval receipt; it was not changed.'; return 1; }
    [[ -z "${CLASSPI_APPROVED_SHA:-}" || "$CLASSPI_APPROVED_SHA" == "$expected" ]] ||
      { classpi_stop 'A different release is already approved. Use the reviewed update procedure.'; return 1; }
  else
    expected="${CLASSPI_APPROVED_SHA:-}"
  fi
  classpi_source_guard "$expected" || return 1
  printf '%s\n' "$expected"
}
classpi_run_lock() {
  local file lock
  file="$(classpi_metadata)" || return 1
  lock="${file%/*}/classpi-run.lock"
  [[ ! -L "$lock" && ( ! -e "$lock" || ( -f "$lock" && -O "$lock" ) ) ]] ||
    { classpi_stop 'Unexpected run lock; it was left unchanged.'; return 1; }
  # The wrapper and direct scripts share the same lock. Preserve an inherited
  # lock FD only if it resolves to the same inode; otherwise acquire our own.
  if [[ ! "$lock" -ef "/proc/$$/fd/9" ]]; then
    exec 9>>"$lock"
  fi
  flock -n 9 || { classpi_stop 'ClassPi is already starting or running from this checkout.'; return 1; }
}

# Install the trusted next-run entry point and receipt only after first verified
# setup. Never replace an unrelated command or approve a different release.
classpi_install_launcher() {
  local expected="$1" operation="${2:-install}" root share bin launcher receipt dir mode
  root="$(pwd -P)"
  [[ "$root" != *$'\n'* ]] || { classpi_stop 'Unsupported newline in source path.'; return 1; }
  share="$HOME/.local/share/classpi"
  bin="$HOME/.local/bin"
  for dir in "$HOME/.local" "$HOME/.local/share" "$share" "$bin"; do
    if [[ ! -e "$dir" && ! -L "$dir" ]]; then
      if [[ "$operation" == check ]]; then continue; fi
      mkdir -m 700 -- "$dir" || return 1
    fi
    [[ -d "$dir" && ! -L "$dir" && -O "$dir" ]] ||
      { classpi_stop 'Unexpected local launcher directory; it was left unchanged.'; return 1; }
    mode="$(stat -c %a -- "$dir")" || return 1
    (( (8#$mode & 8#022) == 0 )) ||
      { classpi_stop 'Local launcher directory is writable by other users.'; return 1; }
  done
  [[ ! -e "$share" || "$(stat -c %a -- "$share")" == 700 ]] ||
    { classpi_stop 'ClassPi launcher directory is not private.'; return 1; }
  launcher="$bin/classpi"
  receipt="$share/approved-checkout"
  if [[ -e "$receipt" || -L "$receipt" ]]; then
    [[ -f "$receipt" && ! -L "$receipt" && -O "$receipt" && "$(stat -c %a -- "$receipt")" == 600 ]] &&
      cmp -s -- "$receipt" <(printf '%s\n%s\n' "$root" "$expected") ||
      { classpi_stop 'An existing checkout receipt differs; use the reviewed update procedure.'; return 1; }
  fi
  if [[ -e "$launcher" || -L "$launcher" ]]; then
    [[ -f "$launcher" && ! -L "$launcher" && -O "$launcher" && "$(stat -c %a -- "$launcher")" == 700 ]] &&
      cmp -s -- "$launcher" scripts/classpi-launcher.sh ||
      { classpi_stop 'An existing ClassPi command differs; it was not overwritten.'; return 1; }
  elif [[ "$operation" != check ]]; then
    (set -o noclobber; cat scripts/classpi-launcher.sh > "$launcher") && chmod 700 -- "$launcher" ||
      { classpi_stop 'Could not create the local ClassPi command.'; return 1; }
  fi
  if [[ "$operation" != check && ! -e "$receipt" && ! -L "$receipt" ]]; then
    (set -o noclobber; printf '%s\n%s\n' "$root" "$expected" > "$receipt") ||
      { classpi_stop 'Could not create the local checkout receipt.'; return 1; }
  fi
  if [[ "$operation" != check ]]; then printf 'Next time: ~/.local/bin/classpi start --lan\n'; fi
}
