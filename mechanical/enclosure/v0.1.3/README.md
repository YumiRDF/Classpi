# ClassPi — modular enclosure concept v0.1.3

**Inspectable source and evidence only. Not a print release or physical-fit approval.** The enclosure's electronic tray, separate room-air pod and separate indicator cassette retain the same canonical geometry as [accepted enclosure concept v0.1.1](../v0.1.1/QA-ACCEPTANCE.md). The [earlier geometry overview](../v0.1.1/preview.png) illustrates this unchanged concept. The v0.1.3 changes improve the placement contract and evidence validation, not the physical design.

- The source-derived pose manifest ties OpenSCAD assembly, approximate connector envelopes, preview and static clearance tests to one coordinate contract.
- Verification independently remeasures the topology of hash-bound meshes and rejects contradictory or malformed clearance reports rather than trusting their saved pass labels.
- Eight mesh topology/geometry checks, 15 bare-proxy and nine approximate attached-plug clearance comparisons passed independently. All 20 documented negative mutation groups plus ten additional independent variants were rejected as expected. See [QA acceptance](QA-ACCEPTANCE.md), [manifest design](POSE-MANIFEST.md) and [report-integrity design](REPORT-INTEGRITY.md).

This directory publishes browsable source and JSON evidence. No new compressed archive, binary STL payload or generated preview is distributed here. The JSON manifest and reports identify the exact tested source and binary export set; they are historical test evidence, not proof that a different local export set is eligible. A fresh build generates its own binary hashes, manifest, reports and preview, and checks canonical geometry against the accepted baseline.

## Reproduce locally (concept-only)

Use OpenSCAD 2021.01, Python 3, NumPy and Pillow. The three frozen illustrative component STL references are already published in [component reference v0.1.1](../../components/v0.1.1/exports/); their exact byte hashes are in COMPONENT-REFERENCES.sha256. From a local checkout, enter mechanical/enclosure/v0.1.3 and run:

~~~bash
mkdir -p component-references
cp ../../components/v0.1.1/exports/am2302-reference.stl component-references/
cp ../../components/v0.1.1/exports/bme-bmp280-reference.stl component-references/
cp ../../components/v0.1.1/exports/traffic-light-reference.stl component-references/
sha256sum -c COMPONENT-REFERENCES.sha256
bash export.sh
python3 -B check_reports.py
python3 -B test_pose_manifest.py > mutation-regression.json
~~~

The build runs OpenSCAD for the eight local concept STLs, writes a source/mesh-bound manifest and regenerates validation and preview. CGAL may output geometrically identical triangles in a different binary order, so a fresh manifest digest can differ while canonical geometry remains identical. Do not copy enclosure STLs from v0.1.1 and assume v0.1.3 report hashes still match; rebuild. Source and manifest are millimetres. Generated STLs are **not approved for printing or installation**.

For CAD inspection, open enclosure.scad in OpenSCAD after placing the three exact reference meshes as above. part="open", part="assembled" and part="exploded" show provisional placements. show_plug_keepouts=true shows estimated connector boxes; it does not establish physical clearance. part="manifest" emits the source contract. Do not select real fasteners or mounts from the estimates.

## Physical gates

The Raspberry Pi board outline and four mounting centres follow the [official Pi 4 drawing](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf). Actual installed cooler, connector and cable-bend envelopes, mounting hole/underside features, fasteners/feet, SD/port service access, LED-driver size and wiring safety, printer/material and slicing, dimensional unpowered fit gauges and independent thermal comparison remain unverified. See [measurement checklist](GAPS.md) and the [component fit-gauge acceptance](../../components/v0.1.1/QA-ACCEPTANCE.md). No powered wiring, print, full enclosure assembly or final physical release is implied by these CAD checks.
