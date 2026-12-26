# Offline dashboard fingerprint helper v0.1.1

26 December 2026 · Formatting-only successor of independently accepted [v0.1.0](https://github.com/YumiRDF/Classpi/tree/ff0cb51161c65b550cc79f41d5d847cd27c15be9/tools/frontend-fingerprint-v0.1.0); new helper revision requires its own CI and review. The helper reports v0.1.1 while the exact immutable v0.1.0 reference version, manifest and nine reviewed assets are unchanged.

Compare saved full decoded response bodies against the nine exact frontend assets pinned to reviewed public source `2e1c8d125632aa639bdb094c21a81a7a495ba4b7`. The reference manifest includes root HTML, JS, CSS, favicon and four local fonts. Every reviewed local source blob, size and SHA-256 must match before comparison. A different same-length JavaScript asset with the unchanged root HTML is correctly reported as mismatch; a non-200 or missing body is incomplete, not evidence of identity. The helper does not contact a server, acquire a capture, or prove its origin.

Generate reproducible synthetic fixtures and run standard-library tests from this directory using an exact local reviewed source checkout:

```sh
python3 -B make_synthetic_fixtures.py --source-root /path/to/reviewed/source --output /path/to/new/fixtures
python3 -B fingerprint.py --source-root /path/to/reviewed/source --capture /path/to/new/fixtures/matching
python3 -B fingerprint.py --source-root /path/to/reviewed/source --capture /path/to/new/fixtures/mixed-assets-mismatch
CLASSPI_REVIEWED_SOURCE=/path/to/reviewed/source python3 -B -m unittest -v test_fingerprint.py
```

The two fixture sets deliberately copy exact source bytes or flip a single byte of one JavaScript response without changing its size. Historical independent verification of the pinned v0.1.0 source on Python 3.12.16 and 3.13.5 passed all 14 tests plus 19 additional malformed, missing, non-200 and mismatch cases. These observations are not a new execution result for v0.1.1. Nine of nine exact responses match (exit 0); eight of nine with the changed asset correctly report mismatch (exit 1). Incomplete or invalid capture exits 2, invalid reviewed source/manifest exits 3.

Targets and physical operation remain **NOT VERIFIED** in every report. Actual Pi capture, source provenance and maintenance, backend version, headless startup, retained history, sensors, LED, phone/PC access, weather and MQTT are separate acceptance steps. Use this tool with an independently authorized, saved response set only; do not infer an actual installation from synthetic fixtures. A future frontend revision requires a separately reviewed reference manifest.
