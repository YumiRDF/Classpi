#!/usr/bin/env bash
# Install ClassPi in a guarded user-owned venv. Target: Raspberry Pi OS Trixie ARM64.
set -euo pipefail
umask 077

readonly UV_VERSION=0.13.15
readonly UV_ARCHIVE=uv-aarch64-unknown-linux-gnu.tar.gz
readonly UV_SHA256=9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767
readonly UV_URL="https://releases.astral.sh/github/uv/releases/download/$UV_VERSION/$UV_ARCHIVE"
readonly VENV_MARKER=classpi-pi-venv-v1

die() { printf 'ClassPi setup stopped: %s\n' "$*" >&2; exit 1; }
unsupported() { printf 'ClassPi setup stopped: %s\n' "$*" >&2; exit 2; }
usage() {
  cat <<'HELP'
Usage: bash scripts/install-pi.sh [--dry-run]
Supported target: Raspberry Pi OS (Debian Trixie), 64-bit ARM, Python 3.13.
  --dry-run  Read-only platform and installation plan; no download or changes.
Run as your own ordinary Pi user, not with sudo. Only missing git, curl and
CA-certificate packages may require sudo; no full OS upgrade/reflash.
The installer uses pinned uv and the existing public source/lockfile and
creates or updates only its explicitly marked project virtual environment.
HELP
}

dry_run=false
case "${1-}" in
  "") ;;
  --dry-run) dry_run=true; shift ;;
  --help|-h) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac
[[ $# -eq 0 ]] || { usage >&2; exit 2; }
repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -- "$repo_root"
[[ -f pyproject.toml && -f uv.lock && -f src/smart_classroom/__main__.py && -f web/index.html ]] ||
  die 'Source/lock/app files are missing. Clone the reviewed Classpi repository first.'
[[ $EUID -ne 0 ]] || unsupported 'Use your own non-root Pi user, not sudo for this script.'

# OS metadata is a local read-only preflight, not an instruction file.
[[ -r /etc/os-release ]] || unsupported 'Cannot identify the operating system.'
codename="$(sed -n 's/^VERSION_CODENAME=//p' /etc/os-release | tr -d '"')"
arch="$(uname -m)"
package_arch="$(dpkg --print-architecture 2>/dev/null || true)"
python_bin=/usr/bin/python3
python_version="$("$python_bin" -I -c 'import sys; print(sys.version.split()[0])' 2>/dev/null || true)"
pi_model=
if [[ -r /proc/device-tree/model ]]; then
  pi_model="$(tr -d '\000' < /proc/device-tree/model)"
elif [[ -r /sys/firmware/devicetree/base/model ]]; then
  pi_model="$(tr -d '\000' < /sys/firmware/devicetree/base/model)"
fi
printf 'Platform: %s; kernel: %s; Debian architecture: %s; Python: %s\n' \
  "${codename:-unknown}" "$arch" "${package_arch:-unknown}" "${python_version:-unavailable}"
if [[ $codename != trixie || $arch != aarch64 || $package_arch != arm64 || $python_version != 3.13.* || "$pi_model" != *"Raspberry Pi"* ]]; then
  unsupported 'Expected a Raspberry Pi with Trixie ARM64 (aarch64/arm64) and system Python 3.13. No changes made.'
fi

missing=()
for package in git curl ca-certificates; do
  if [[ "$(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null || true)" != installed ]]; then
    missing+=("$package")
  fi
done
if (("${#missing[@]}" > 0)); then
  printf 'Missing required Debian packages: %s\n' "${missing[*]}"
else
  printf 'Required Debian packages are already installed.\n'
fi
if command -v git >/dev/null; then
  git rev-parse --is-inside-work-tree >/dev/null 2>&1 ||
    die 'Run from a Git source checkout, rather than a copied SD image or arbitrary directory.'
  [[ -z "$(git status --porcelain --untracked-files=normal)" ]] ||
    die 'Source checkout has changes; review them or use a fresh clone. No reset performed.'
  printf 'Source commit: %s\n' "$(git rev-parse --verify HEAD)"
else
  printf 'Git source identity will be checked after installing the missing bootstrap package.\n'
fi

# Refuse to take ownership of an arbitrary existing environment.
venv_dir="$repo_root/.venv"
marker="$venv_dir/.classpi-installer"
if [[ -e "$venv_dir" || -L "$venv_dir" ]]; then
  [[ -d "$venv_dir" && ! -L "$venv_dir" && -O "$venv_dir" ]] ||
    die '.venv exists but is not a user-owned real project directory; left unchanged.'
  [[ -f "$marker" && ! -L "$marker" && "$(cat -- "$marker")" == "$VENV_MARKER" ]] ||
    die '.venv was not created by this installer. It is left unchanged; use a fresh clone or review it manually.'
  [[ -x "$venv_dir/bin/python" && -f "$venv_dir/pyvenv.cfg" ]] ||
    die 'Managed .venv is incomplete. It was not replaced; review it or use a fresh clone.'
  "$venv_dir/bin/python" -I - "$venv_dir" <<'PY' ||
import pathlib
import sys
valid = (
    sys.version_info[:2] == (3, 13)
    and sys.prefix != sys.base_prefix
    and pathlib.Path(sys.prefix).resolve() == pathlib.Path(sys.argv[1]).resolve()
)
raise SystemExit(0 if valid else 1)
PY
    die 'Existing managed environment uses an incompatible interpreter; left unchanged.'
  venv_exists=true
else
  venv_exists=false
fi

# Use an existing exact version if present; never overwrite another system uv.
uv_dir="$HOME/.local/share/classpi/uv/$UV_VERSION"
uv_bin=
exact_uv() {
  local result
  [[ -x "$1" && -f "$1" ]] || return 1
  result="$("$1" --version 2>/dev/null)" || return 1
  [[ "$result" == "uv $UV_VERSION" || "$result" == "uv $UV_VERSION "* ]]
}
if candidate="$(command -v uv 2>/dev/null)" && exact_uv "$candidate"; then
  uv_bin="$candidate"
elif [[ -e "$uv_dir" || -L "$uv_dir" ]]; then
  [[ -d "$uv_dir" && ! -L "$uv_dir" && -O "$uv_dir" ]] ||
    die 'Existing ClassPi uv path is not a user-owned directory; left unchanged.'
  exact_uv "$uv_dir/uv" ||
    die 'Existing ClassPi uv directory is incomplete or contains a different version. It is left unchanged.'
  uv_bin="$uv_dir/uv"
fi

# Verify the lock only refers to expected public package sources; never print URLs
# that could contain credentials. Network install uses isolated uv configuration.
"$python_bin" -I - "$repo_root/uv.lock" <<'PY' ||
import sys
import tomllib
from urllib.parse import urlsplit
with open(sys.argv[1], "rb") as file:
    lock = tomllib.load(file)
for package in lock.get("package", []):
    source = package.get("source")
    if source not in ({"registry": "https://pypi.org/simple"}, {"editable": "."}):
        raise SystemExit(1)
    artifacts = list(package.get("wheels", []))
    if "sdist" in package:
        artifacts.append(package["sdist"])
    for artifact in artifacts:
        url = urlsplit(artifact["url"])
        if url.scheme != "https" or url.netloc != "files.pythonhosted.org":
            raise SystemExit(1)
PY
  die 'Unexpected nonpublic dependency source in uv.lock; review the lock before installing.'

if $dry_run; then
  printf 'DRY RUN — no package installation, download, virtual environment or source changes.\n'
  if (("${#missing[@]}" > 0)); then
    printf 'Would run sudo apt-get update and install only missing bootstrap packages: %s\n' "${missing[*]}"
  fi
  if [[ -z "$uv_bin" ]]; then
    printf 'Would fetch official ARM64 uv %s, verify pinned SHA256 and install a private user copy.\n' "$UV_VERSION"
  else
    printf 'Would reuse exact installed uv %s.\n' "$UV_VERSION"
  fi
  printf 'Would %s the project-owned Python 3.13 .venv and run uv sync --locked --no-dev.\n' \
    "$($venv_exists && printf 'reuse' || printf 'create')"
  printf 'Mock-only runtime, no service installation or GPIO/network configuration change.\n'
  exit 0
fi

# One installer at a time in this checkout; remove only our empty lock on exit.
install_lock="$repo_root/.classpi-installing"
mkdir -- "$install_lock" 2>/dev/null ||
  die 'Another setup may be active (.classpi-installing exists). Confirm it stopped before removing only that empty lock.'
temp_dir=
cleanup() {
  if [[ -n "$temp_dir" ]]; then
    rm -f -- "$temp_dir/$UV_ARCHIVE" "$temp_dir/uv"
    rmdir -- "$temp_dir" 2>/dev/null || true
  fi
  rmdir -- "$install_lock" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if (("${#missing[@]}" > 0)); then
  command -v sudo >/dev/null || die 'Missing bootstrap packages; ask the Pi administrator to install them.'
  printf 'Installing only missing bootstrap packages; this may ask your sudo password.\n'
  sudo apt-get update
  # Abort before the install if APT plans to upgrade or remove existing
  # system packages. This is a conservative safety guard, not an OS update.
  plan="$(LC_ALL=C apt-get -s install --no-install-recommends --no-upgrade --no-remove "${missing[@]}")" ||
    die 'APT could not plan the minimal bootstrap installation; review with the Pi administrator.'
  if grep -Eq '^Inst [^[:space:]]+ \[|^Remv |^[1-9][0-9]* upgraded,|, [1-9][0-9]* to remove' <<<"$plan"; then
    die 'APT would upgrade or remove existing system packages; stopped before installation.'
  fi
  sudo apt-get install -y --no-install-recommends --no-upgrade --no-remove "${missing[@]}"
fi
command -v git >/dev/null && command -v curl >/dev/null &&
  [[ -r /etc/ssl/certs/ca-certificates.crt ]] ||
  die 'git, curl or usable CA certificate bundle is missing; stop and review bootstrap packages.'
git rev-parse --is-inside-work-tree >/dev/null 2>&1 ||
  die 'Run from a Git source checkout, rather than a copied SD image or arbitrary directory.'
[[ -z "$(git status --porcelain --untracked-files=normal)" ]] ||
  die 'Source checkout has changes; review them or use a fresh clone. No reset performed.'
printf 'Installing reviewed source commit %s\n' "$(git rev-parse --verify HEAD)"

if [[ -z "$uv_bin" ]]; then
  temp_dir="$(mktemp -d)"
  printf 'Downloading pinned official ARM64 uv %s…\n' "$UV_VERSION"
  curl --proto '=https' --tlsv1.2 --fail --location --silent --show-error \
    --connect-timeout 15 --max-time 180 --output "$temp_dir/$UV_ARCHIVE" "$UV_URL"
  printf '%s  %s\n' "$UV_SHA256" "$temp_dir/$UV_ARCHIVE" | sha256sum --check - ||
    die 'uv archive checksum mismatch. No binary was installed.'
  # Extract only the expected executable to our already-created temp file; no
  # archive-supplied path is written elsewhere. The official archive is pinned.
  archive_member=uv-aarch64-unknown-linux-gnu/uv
  tar -xOzf "$temp_dir/$UV_ARCHIVE" -- "$archive_member" > "$temp_dir/uv"
  [[ -s "$temp_dir/uv" ]] || die 'The cached archive has no expected uv executable.'
  chmod 700 -- "$temp_dir/uv"
  exact_uv "$temp_dir/uv" || die 'The downloaded executable does not report the pinned uv version.'
  mkdir -p -- "$(dirname -- "$uv_dir")"
  [[ ! -e "$uv_dir" && ! -L "$uv_dir" ]] ||
    die 'Private uv directory appeared during setup; it was not overwritten. Run setup again to review it.'
  mkdir -m 700 -- "$uv_dir"
  install -m 700 -- "$temp_dir/uv" "$uv_dir/uv"
  uv_bin="$uv_dir/uv"
  printf 'Private uv %s installed; no shell profiles or other uv copies changed.\n' "$UV_VERSION"
fi

# The project lock uses only public PyPI. Start uv without inherited custom
# indexes, tokens, active-venv or insecure TLS options; use the OS CA bundle.
run_uv() {
  env -i HOME="$HOME" PATH="/usr/bin:/bin" LANG=C.UTF-8 \
    UV_PROJECT_ENVIRONMENT="$venv_dir" UV_PYTHON_DOWNLOADS=never \
    UV_SYSTEM_CERTS=true UV_NO_CONFIG=true \
    UV_CACHE_DIR="$HOME/.cache/classpi/uv" "$uv_bin" "$@"
}
if ! $venv_exists; then
  [[ ! -e "$venv_dir" && ! -L "$venv_dir" ]] ||
    die '.venv appeared during setup; it was not overwritten.'
  run_uv venv --python "$python_bin" --no-python-downloads --no-managed-python "$venv_dir"
  printf '%s\n' "$VENV_MARKER" > "$marker"
fi
# Only this marked, project-owned environment is synced. No pip system installs.
run_uv sync --locked --no-dev --python "$python_bin" --no-python-downloads --no-managed-python
"$venv_dir/bin/python" -I - <<'PY'
import importlib.metadata
import sys
assert sys.version_info[:2] == (3, 13)
for package in ("smart-classroom", "fastapi", "uvicorn", "httpx", "paho-mqtt"):
    print(f"{package}: {importlib.metadata.version(package)}")
PY
printf '\nClassPi dependencies are installed. This did not start or deploy the service.\n'
printf 'On this Pi: bash scripts/start-pi.sh\n'
printf 'On an approved private LAN: bash scripts/start-pi.sh --lan\n'
