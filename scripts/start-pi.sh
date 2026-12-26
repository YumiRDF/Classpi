#!/usr/bin/env bash
# Foreground, read-only mock dashboard. No GPIO, school broker, or credentials.
set -euo pipefail
umask 077

readonly STATE_MARKER=classpi-mock-state-v1
die() { printf 'ClassPi start stopped: %s\n' "$*" >&2; exit 1; }
usage() {
  cat <<'HELP'
Usage: bash scripts/start-pi.sh [--lan [IPv4]] [--port PORT] [--state-dir ABS_PATH] [--dry-run]
Default: mock mode, http://127.0.0.1:8080/, settings read-only.
  --lan [IPv4]   Explicitly serve read-only HTTP on approved private Ethernet/Wi-Fi.
                 Auto-select only if there is exactly one eligible private address.
  --port PORT    Local TCP port, 1024-65535 (default 8080).
  --state-dir    Existing empty or ClassPi-marked private directory (absolute path);
                 default is .smart-classroom-state/ in the checkout.
  --dry-run      Read-only preflight and URL; no state writes or server.
Ctrl+C stops the foreground process. Do not forward the port to the internet.
HELP
}
lan=false
requested_ip=
port=8080
state_arg=
dry_run=false
preflight_only=false
while (($#)); do
  case "$1" in
    --lan)
      $lan && die '--lan specified twice.'
      lan=true
      shift
      if (($#)) && [[ "$1" != -* ]]; then
        requested_ip="$1"; shift
      fi
      ;;
    --port)
      (($# >= 2)) || die '--port needs a number.'
      port="$2"; shift 2
      ;;
    --state-dir)
      (($# >= 2)) || die '--state-dir needs an existing absolute directory.'
      state_arg="$2"; shift 2
      ;;
    --dry-run) dry_run=true; shift ;;
    --preflight) preflight_only=true; shift ;;
    --help|-h) usage; exit 0 ;;
    *) usage >&2; die 'Unknown option.' ;;
  esac
done
[[ "$port" =~ ^[0-9]{1,5}$ ]] || die 'Port must be an integer from 1024 to 65535.'
port="$((10#$port))"
((port >= 1024 && port <= 65535)) || die 'Use an unprivileged port from 1024 to 65535.'
[[ $EUID -ne 0 ]] || die 'Use your own non-root Pi user, not sudo for this script.'

repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -- "$repo_root"
source scripts/classpi-source.sh
classpi_approved_sha >/dev/null
if ! $dry_run && ! $preflight_only; then classpi_run_lock; fi
[[ -f web/index.html && -d web/assets && -f src/smart_classroom/__main__.py ]] ||
  die 'ClassPi source/dashboard files are incomplete. Use the reviewed repository.'
# System Python can inspect network/state before any venv installation.
preflight_python=/usr/bin/python3
[[ -x "$preflight_python" ]] || die 'System Python is missing.'

host=127.0.0.1
if $lan; then
  command -v ip >/dev/null || die 'Local interface discovery unavailable (ip command missing). Use loopback or ask the network administrator.'
  # Read-only address inventory. Keep only locally assigned RFC1918 addresses
  # on conventional Ethernet/Wi-Fi interfaces. No wildcard, VPN or container binding.
  if ! addresses="$(ip -4 -o addr show up scope global 2>/dev/null)"; then
    die 'Could not read local interface addresses. No server started.'
  fi
  candidates="$(
    printf '%s\n' "$addresses" | "$preflight_python" -I -c '
import ipaddress
import re
import sys

nets = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
seen = set()
for line in sys.stdin:
    fields = line.split()
    if len(fields) < 4 or fields[2] != "inet":
        continue
    iface = fields[1]
    # @ usually means a virtual peer-attached link; do not auto-select it.
    if "@" in iface or not re.fullmatch(r"(?:eth|en|wl)[A-Za-z0-9_.-]*", iface):
        continue
    try:
        addr = ipaddress.IPv4Interface(fields[3]).ip
    except ValueError:
        continue
    if any(addr in net for net in nets) and str(addr) not in seen:
        print(f"{iface}\t{addr}")
        seen.add(str(addr))
'
  )"
  [[ -n "$candidates" ]] ||
    die 'No eligible private Ethernet/Wi-Fi IPv4 found. Connect the Pi and phone/PC to an approved private LAN, or use loopback.'
  if [[ -n "$requested_ip" ]]; then
    host="$(printf '%s\n' "$candidates" | awk -v wanted="$requested_ip" '$2 == wanted {print $2; exit}')"
    [[ -n "$host" ]] || die 'Requested IP is not an eligible, locally assigned private Ethernet/Wi-Fi IPv4.'
  else
    count="$(printf '%s\n' "$candidates" | wc -l)"
    if [[ "$count" -ne 1 ]]; then
      printf 'Several private Ethernet/Wi-Fi addresses are available:\n%s\n' "$candidates" >&2
      die 'Choose the address on your approved local network: bash scripts/start-pi.sh --lan <IPv4>'
    fi
    host="$(printf '%s\n' "$candidates" | awk '{print $2}')"
  fi
fi

if [[ -n "$state_arg" ]]; then
  [[ "$state_arg" = /* && -d "$state_arg" && ! -L "$state_arg" ]] ||
    die '--state-dir must be an existing real directory with an absolute path.'
  state_dir="$(cd -- "$state_arg" && pwd -P)"
else
  state_dir="$repo_root/.smart-classroom-state"
fi
marker="$state_dir/.classpi-mock-state"
state_exists=false
if [[ -e "$state_dir" || -L "$state_dir" ]]; then
  state_exists=true
  [[ -d "$state_dir" && ! -L "$state_dir" && -O "$state_dir" ]] ||
    die 'State directory is not a private user-owned real directory; leave it unchanged.'
  [[ "$(stat -c '%a' -- "$state_dir")" == 700 ]] ||
    die 'Existing state directory is not private mode 700; leave it unchanged and use a new private state directory.'
  if [[ -e "$marker" || -L "$marker" ]]; then
    [[ -f "$marker" && ! -L "$marker" && "$(cat -- "$marker")" == "$STATE_MARKER" ]] ||
      die 'Existing state marker is unrecognized; leave it unchanged.'
  elif [[ -n "$(find "$state_dir" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
    die 'Existing nonempty unmarked state directory is not touched. Use a new private temporary directory or review it first.'
  fi
fi

# Detect an occupied port before creating a state directory. This is only a
# preflight; the server must still acquire the actual listening socket.
"$preflight_python" -I - "$host" "$port" <<'PYPORT' ||
import socket
import sys
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind((sys.argv[1], int(sys.argv[2])))
PYPORT
  die 'Port already in use or unavailable. Stop the previous server; no state changed.'

# Fail closed on an existing collector lease or ambiguous same-checkout Python process.
"$preflight_python" -I scripts/classpi-process.py preflight "$(git rev-parse --absolute-git-dir)" "$repo_root" "$state_dir" ||
  die 'ClassPi may already be running. Stop the existing server before setup or start.'
if $preflight_only; then
  printf 'Preflight passed: source, target address, port and existing state checked. No changes.\n'
  exit 0
fi
venv_dir="$repo_root/.venv"
python_bin="$venv_dir/bin/python"
[[ -d "$venv_dir" && ! -L "$venv_dir" && -O "$venv_dir" && -f "$venv_dir/pyvenv.cfg" && -x "$python_bin" ]] ||
  die 'Project virtual environment missing or unsuitable. Run bash scripts/install-pi.sh on a supported Pi first.'
"$python_bin" -I - "$venv_dir" <<'PY' ||
import importlib.metadata
import pathlib
import sys
valid = (
    (3, 12) <= sys.version_info[:2] < (3, 14)
    and sys.prefix != sys.base_prefix
    and pathlib.Path(sys.prefix).resolve() == pathlib.Path(sys.argv[1]).resolve()
)
if not valid:
    raise SystemExit(1)
for name in ("smart-classroom", "fastapi", "uvicorn", "httpx", "paho-mqtt"):
    importlib.metadata.version(name)
PY
  die 'Project interpreter or dependencies not ready. Install reviewed locked dependencies first.'

printf 'ClassPi URL: http://%s:%s/\n' "$host" "$port"
printf 'Mode: MOCK — simulated data only; settings read-only; no school MQTT or real GPIO.\n'
if $lan; then
  printf 'Private LAN access: use this URL from a phone/PC on the same approved network.\n'
  printf 'HTTP is not encrypted. No firewall changes or port forwarding; never expose this to the internet.\n'
else
  printf 'Loopback only: accessible from this computer, not other LAN devices.\n'
fi
if $dry_run; then
  printf 'DRY RUN — no server or state-directory changes.\n'
  exit 0
fi

if ! $state_exists; then
  mkdir -m 700 -- "$state_dir"
fi
# If the directory was empty/new, mark our ownership without replacing any data.
if [[ ! -e "$marker" ]]; then
  (set -o noclobber; printf '%s\n' "$STATE_MARKER" > "$marker") ||
    die 'State marker appeared during setup; no server started.'
fi

printf 'Starting in the foreground. Stop with Ctrl+C.\n'
# Clean environment ensures no inherited admin token, mode, school credentials
# or unrelated app configuration can accidentally enable real/external behavior.
exec env -i HOME="$HOME" PATH="/usr/bin:/bin" LANG=C.UTF-8 \
  PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
  SMART_CLASSROOM_MODE=mock SMART_CLASSROOM_HOST="$host" SMART_CLASSROOM_PORT="$port" \
  SMART_CLASSROOM_STATE_DIR="$state_dir" SMART_CLASSROOM_WEB_DIR="$repo_root/web" \
  SMART_CLASSROOM_SAMPLE_INTERVAL_S=60 SMART_CLASSROOM_STALE_AFTER_S=180 \
  SMART_CLASSROOM_ADMIN_TOKEN= "$python_bin" -m smart_classroom
