#!/usr/bin/env bash
# Beginner entry point. Never downloads source or promotes a different release.
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source scripts/classpi-source.sh
usage() {
  cat <<'HELP'
ClassPi:
  bash scripts/classpi.sh setup --approved-sha SHA [--lan [IPv4]] [--dry-run]
  bash scripts/classpi.sh start [--lan [IPv4]] [--dry-run]
  bash scripts/classpi.sh status
  bash scripts/classpi.sh stop
Setup installs locked dependencies, then starts the dashboard in this terminal.
Start defaults to this computer only; --lan allows your approved private network.
Ctrl+C also stops the dashboard. No boot service, GPIO, MQTT, or automatic updates.
HELP
}
action="${1:-help}"
if [[ "$action" == help || "$action" == --help || "$action" == -h ]]; then usage; exit 0; fi
shift
[[ $EUID -ne 0 ]] || { classpi_stop 'Run as your ordinary Pi user, not sudo.'; exit 1; }
approved=
dry=false
start_args=()
while (($#)); do
  case "$1" in
    --approved-sha)
      [[ "$action" == setup && $# -ge 2 && -z "$approved" ]] || { usage >&2; exit 2; }
      approved="$2"; shift 2 ;;
    --dry-run) dry=true; shift ;;
    --lan)
      start_args+=("$1"); shift
      if (($#)) && [[ "$1" != -* ]]; then start_args+=("$1"); shift; fi ;;
    *) usage >&2; exit 2 ;;
  esac
done
case "$action" in setup|start|status|stop) ;; *) usage >&2; exit 2;; esac
if [[ "$action" == status || "$action" == stop ]]; then
  [[ -z "$approved" && "$dry" == false && ${#start_args[@]} -eq 0 ]] || { usage >&2; exit 2; }
fi
if [[ -n "$approved" ]]; then export CLASSPI_APPROVED_SHA="$approved"; fi
receipt="$(classpi_metadata)"
if [[ "$action" != setup && ! -f "$receipt" ]]; then
  classpi_stop 'Setup has not recorded an approved release. Run setup with the approved version.'
  exit 1
fi
expected="$(classpi_approved_sha)"
export CLASSPI_APPROVED_SHA="$expected"
runtime_dir="${receipt%/*}"
if [[ "$action" == status || "$action" == stop ]]; then
  exec /usr/bin/python3 -I scripts/classpi-process.py "$action" "$runtime_dir" "$(pwd -P)"
fi
if [[ "$dry" == true ]]; then
  if [[ "$action" == setup ]]; then
    bash scripts/install-pi.sh --dry-run
    printf 'After successful installation, start with: bash scripts/classpi.sh start'
    if (("${#start_args[@]}" > 0)); then printf ' %q' "${start_args[@]}"; fi
    printf '\n'
  else
    bash scripts/start-pi.sh "${start_args[@]}" --dry-run
  fi
  exit 0
fi
# Exclusive lock for both setup and start; held across exec into the server.
lock="$runtime_dir/classpi-run.lock"
[[ ! -L "$lock" && ( ! -e "$lock" || ( -f "$lock" && -O "$lock" ) ) ]] ||
  { classpi_stop 'Unexpected run lock; it was left unchanged.'; exit 1; }
exec 9>>"$lock"
flock -n 9 || { classpi_stop 'ClassPi is already starting or running from this checkout.'; exit 1; }
if [[ "$action" == setup ]]; then
  /usr/bin/python3 -I scripts/classpi-process.py preflight "$runtime_dir" "$(pwd -P)"
  bash scripts/install-pi.sh
  classpi_source_guard "$expected"
  if [[ ! -e "$receipt" && ! -L "$receipt" ]]; then
    (set -o noclobber; printf '%s\n' "$expected" > "$receipt") ||
      { classpi_stop 'Approval receipt appeared during setup; it was not changed.'; exit 1; }
  fi
fi
# The separately guarded start dry run checks the state and chosen network before launch.
bash scripts/start-pi.sh "${start_args[@]}" --dry-run
/usr/bin/python3 -I scripts/classpi-process.py record "$runtime_dir" "$(pwd -P)" "$$"
exec bash scripts/start-pi.sh "${start_args[@]}"
