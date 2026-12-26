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
    [[ -f "$file" && ! -L "$file" && -O "$file" ]] ||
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
