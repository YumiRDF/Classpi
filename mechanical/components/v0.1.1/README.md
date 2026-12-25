# ClassPi — component and trial-fit reference CAD package v0.1.1

TAK-MECH-001, Takumi / group 04, 26 December 2026. **Patch v0.1.1 supersedes v0.1.0 as a review candidate only.**
**Review candidate only. Not a complete enclosure. Not physically measured or fit-tested.**

## Files to use
- `dimensions.scad` — shared editable nominal and provisional mechanical parameters.
- `components.scad` — three visually representative assemblies plus arrangement preview; intended as CAD reference geometry, **not printable electronic replacements**. Models include vent recesses, chip/connector/lead representations and LED lenses; they do not encode board circuitry, exact internal geometry, approved pinout or exact package/PCB features.
- `fit-coupons.scad` — three small test gauges to check mounting placement before printing a real enclosure. Print with flat base down. Not production mounts, not intended for powered hardware; remove before final installation.
- `exports/*-reference.stl` — assembled single-solid geometry proxies, each in mm; STL loses colour/material.
- `exports/*-fit-coupon.stl` — separate trial-fit gauges.
- `validate_meshes.py`, `validation.json` — reproducible topology/bounds checking and observed result.
- `check_clearance.py`, `clearance.json` — model-to-gauge clash check at intended seating pose with 0.02 mm positive gap. `returned-v0.1.0-bme-clearance.json` retains positive intersection evidence for the superseded candidate.
- `preview_meshes.py`, `preview.png` — colour-coded renders of exported meshes, individually scaled; rendering requires NumPy and Pillow, not a CAD GUI.
- `DIMENSIONS.md` — provenance, limitations and measurement checklist.

## Open/rebuild
Open `components.scad` in OpenSCAD; default `part="all"` previews all models. Set `part` to `"am2302"`, `"bme-bmp280"`, or `"traffic-light"` for its component. For an illustrative installed plug clearance envelope, set `show_plug_keepout=true`; those rough envelopes are **not** measurement-backed. Keep it **false** during the normal STL export. Update the dimension ledger and bump CAD package version after actual measurements. Keep crop/reference photos out of GitHub. All STL coordinates assume millimetres. 
Use installed OpenSCAD 2021.01 or compatible with CGAL.

```bash
./export.sh
python3 validate_meshes.py
python3 check_clearance.py
```

Topology checks assert exactly one connected shell per export, no degenerate triangles, duplicated triangles, boundary/nonmanifold edges, split vertex fans or inconsistent winding; positive signed volume and plausible CAD extent. The test uses vertices rounded to 5 decimal places. It is not a self-intersection proof, tolerance/thermal test, slicer validation, or physical-fit certification. Preserve each version/source and verification hashes. Binary SHA-256 identifies shipped STL bytes; OpenSCAD/CGAL can order identical triangles differently on rebuild. Canonical geometry SHA-256 sorts rounded vertices and triangles and serves comparison for geometrically identical builds; signed winding/topology remain separate tests. 
All six outputs were generated via OpenSCAD 2021.01, CGAL reported simple objects, and passed the independent mesh topology script on the cloud executor. Independent Ritsu review of v0.1.0 found a real positive-volume collision between its raised mounting boss and the represented rear chip. Both Ritsu and Takumi reproduced it using CGAL intersection of exact exported meshes: 100 triangles, 1.744901 mm³ at +5.42 mm seating translation. Patch v0.1.1 removes the raised boss and uses the lower-plate hole as a non-loading optical locator. The device would rest on nominal 0.6 mm edge zones, with a 3 mm trial air gap below the PCB underside; before real fit the owner must verify the actual rear edges/parts are clear. Low plate hole is not a mounting point or invitation to drive a screw through unsupported PCB. All three proxy/gauge pairs return empty intersection at X/Y aligned and Z = 2.42, 5.42, and 4.92 mm respectively (0.02 mm positive gap to avoid shared seating faces). Empty intersection demonstrates clearance of the **represented** nominal geometry in one pose only, not insertion motion, board/printing tolerance, unknown rear parts, solder, plugs or physical fit. No physical assembly, printer, CAD GUI, slicer or electronics test occurred.

## Fit coupons — proposed steps
1. Confirm partial geometry against the actual measurements from DIMENSIONS.md. Pick a verified material/printer/settings; calibrate hole-size and XY compensation. No fastener selection based solely on model guesses.
2. Slice the three small coupons individually with base at Z=0, using the printer's profile. Inspect every layer for stable wall bridges/bosses and correct dimensions. Print disconnected from hardware; check for warping, burrs, material degradation. Let printed plastic cool off-gas away from sensors before dry-fit.
3. Unpowered: rest AM2302 against back gauge, do not cover vents or squeeze pins. First visually compare actual purple board rear parts to the narrow side-rail support strips; hold above the gauge if any uncertainty. Only if the edges are clear, rest the purple PCB over the raised edge supports and check the lower-plate alignment hole visually. Do not fasten through it or press on board. Verify no contact with any rear parts. For T-shaped LED, rest its two hole areas on bosses, avoid compression on rear solder, and verify angle header and cable access. Stop if hole placement, screws, body or plug conflict. Never force a part. Measure clearances and return the evidence to Takumi rather than filing parts to hide an error.
4. Only after Ritsu checks fit evidence and Hotaru approves wiring/driver, design the final Pi tray and removable ambient bay. The final enclosure requires Port/SD access, airflow/thermal isolation, cable routing, ventilation/open sensor port, and actual owner fit/thermal verification.

## Release gate
Handoff v0.1.1 proposed, not accepted yet; v0.1.0 returned by Ritsu and superseded, its source/exports/evidence preserved outside this package. Relevant project gates SC-001 independent humidity measurements, SC-007 traffic-light parity, SC-009 raw pressure data, ENG-001 physical safety. The bracket geometry supports these gates but no rubric requirement is closed by CAD.
Keep editable .scad, validated reference and gauge exports, version and documentation together under a reviewed mechanical design directory; use CAD package semver independent of application version. Do not publish private photos, raw user identifiers or electrical assumptions. Koyori receives a sanitized record; Ritsu reviews CAD and exact export hashes; Hotaru returns electrical, sensor-placement, driver and connector keepouts. Through Kiwi, owner verifies actual fit and thermal acceptance. No shared repository merge/deploy performed by Takumi.
