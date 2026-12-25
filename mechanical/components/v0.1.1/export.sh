#!/usr/bin/env bash
# Reproduce ClassPi TAK-MECH-001 release candidate exports; own local directory.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p exports
for part in am2302 bme-bmp280 traffic-light; do
  openscad --hardwarnings --export-format binstl -D 'show_plug_keepout=false' -D "part=\"$part\"" -o "exports/$part-reference.stl" components.scad
  openscad --hardwarnings --export-format binstl -D "part=\"$part\"" -o "exports/$part-fit-coupon.stl" fit-coupons.scad
done
python3 validate_meshes.py > validation.json
python3 check_clearance.py > clearance.json
