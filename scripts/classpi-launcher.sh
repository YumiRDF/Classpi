#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/bin:/bin
umask 077
die() { printf 'ClassPi stopped: %s\n' "$*" >&2; exit 1; }
[[ $EUID -ne 0 ]] || die 'Run as your ordinary Pi user, not sudo.'
config="$HOME/.local/share/classpi/approved-checkout"
[[ -f "$config" && ! -L "$config" && -O "$config" && "$(stat -c %a -- "$config")" == 600 ]] ||
  die 'No private approved checkout receipt. Ask the project lead for setup.'
mapfile -t lines < "$config"
[[ "${#lines[@]}" -eq 2 && "${lines[0]}" = /* && "${lines[1]}" =~ ^[0-9a-f]{40}$ ]] ||
  die 'Invalid approved checkout receipt.'
root="${lines[0]}"
expected="${lines[1]}"
[[ -d "$root" && ! -L "$root" && -O "$root" ]] || die 'Approved folder is missing or changed.'
cd -- "$root"
[[ "$(pwd -P)" == "$root" ]] || die 'Approved folder path changed.'
actual="$(git rev-parse --verify HEAD)" || die 'Cannot verify the approved version.'
[[ "$actual" == "$expected" ]] || die 'A different version is checked out. Ask the project lead.'
dirty="$(git status --porcelain=v1 --untracked-files=all)" || die 'Cannot verify clean source.'
[[ -z "$dirty" ]] || die 'Project files changed. Leave them intact and ask the project lead.'
export CLASSPI_APPROVED_SHA="$expected"
exec bash scripts/classpi.sh "$@"
