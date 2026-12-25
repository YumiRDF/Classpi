#!/usr/bin/env bash
# Read-only candidate inspection; no install, network, systemd or GPIO action.
set -euo pipefail

candidate_dir=${1:-.}
cd -- "$candidate_dir"
fail() {
  printf 'Preflight blocked: %s\n' "$*" >&2
  exit 1
}
[ -f pyproject.toml ] || fail 'pyproject.toml missing'
[ -f uv.lock ] || fail 'uv.lock missing'
[ -f src/smart_classroom/__main__.py ] || fail 'Python entry point missing'
[ -d web ] || fail 'web asset directory missing'
command -v uv >/dev/null || fail 'uv not installed'

if [ -x .venv/bin/python ]; then
  candidate_python=.venv/bin/python
else
  candidate_python=python3
fi
command -v "$candidate_python" >/dev/null || fail 'candidate Python missing'
"$candidate_python" - <<'PY'
import sys
if not ((3, 12) <= sys.version_info[:2] < (3, 14)):
    raise SystemExit("Preflight blocked: Python 3.12 or 3.13 required")
print("Candidate Python:", sys.version.split()[0])
PY
printf 'uv: '
uv --version
printf 'Kernel architecture: '
uname -m
if [ -r /etc/os-release ]; then
  sed -n 's/^PRETTY_NAME=//p' /etc/os-release
fi
if command -v git >/dev/null && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf 'Candidate commit: '
  git rev-parse --verify HEAD
  # Only report whether modified; do not print unknown filenames or secrets.
  if [ -n "$(git status --porcelain --untracked-files=normal)" ]; then
    fail 'candidate checkout is not clean'
  fi
else
  printf 'Candidate has no Git identity: require independently verified release SHA before deployment.\n' >&2
  exit 1
fi
printf 'Static preflight passed. This does not verify dependencies, hardware, runtime, network, service or release readiness.\n'
