# Source-derived placement contract — v0.1.3

The model uses millimetres. parameters.scad defines nominal dimensions, 12 named component/assembly poses, 0.02 mm test seating clearance and three illustrative plug boxes. enclosure.scad consumes those named values directly for geometry placements, keepout overlays and the source-contract emission. No duplicated numeric assembly positions in Python verification or rendering.

pose_manifest.py obtains the contract using OpenSCAD's part="manifest" textual echo export. It validates expected schema/candidate/units, exact unique keys, finite dimensions and pose components, consistent local/world plug coordinates and documented nominal/test seating offsets. Source files, toolchain version, accepted exact component references and freshly exported STL byte hashes bind the resulting JSON. The manifest is written after a fresh staged build, not used to retrospectively approve stale meshes. Consumers rederive the exact normalized contract and reject stale/altered manifest/source/mesh content.

The published pose-manifest.json belongs to the exact reviewed binary set. Build from the [local source instructions](README.md#reproduce-locally-concept-only) to obtain the local rebuilt manifest, STLs, reports and preview. Equivalent canonical STL geometry may have different binary ordering. Source echo precision in the reviewed OpenSCAD release is appropriate for these nominal design inputs, not arbitrary precision or physical measurements.

The isolation tests edit a pose without changing the source, try the former clashing Y20 sensor origin, increase the air gap from 24 to 26 mm leaving stale outputs, and mutate a report digest. Each ineligible state must fail explicitly. The geometry-invariant test holds all eight accepted canonical v0.1.1 meshes fixed for this reliability-only revision. Changing physical geometry requires a separate reviewed design revision.

See [report-integrity checks](REPORT-INTEGRITY.md) for additional evidence-consistency gates. No measured connector or real fit implied.
