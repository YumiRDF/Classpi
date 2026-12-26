#!/usr/bin/env bash
# Fresh, source-bound candidate geometry; no standalone blessing of stale STLs.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")"
python3 pose_manifest.py build
python3 validate_meshes.py > validation.json
python3 check_clearances.py > clearance.json
python3 check_plug_clearances.py > plug-clearance.json
python3 preview.py
python3 check_reports.py
