# Provisional connector service-path study v0.1.0

**26 December 2026 · Independently reproduced concept study, not a print or fit release.**

The [reviewed enclosure concept v0.1.3](../../enclosure/v0.1.3/README.md) previously checked static seated connector envelopes. This study tests a fixed-orientation rigid box moving along the nominal modeled connector axis, to distinguish a clear seated position from a clear insertion/removal path.

Independent replay using OpenSCAD 2021.01 reproduced all 585 logical comparisons and three controls, with the original 23 source/reference/export byte hashes and all eight canonical enclosure meshes unchanged. The synthetic control proves two individually clear endpoints can miss an obstruction between them. The real project proxies are longer than the tested strokes, so their two endpoint boxes cover the modeled sweep; no actual interior-only clash is claimed.

| Nominal trial withdrawal | AM2302 proxy | BME/BMP proxy | Indicator proxy |
|---|---|---|---|
| 0–1 mm | No positive intersection | No positive intersection | No positive intersection |
| 3 mm | Pod tray | Pod tray | No positive intersection |
| 5–8 mm | Pod tray and left bridge | Pod tray | No positive intersection |

These are modeled intersections of provisional rigid proxies with included fixed parts, not actual connector travel, mating, wiring, finger access, cable bend/strain, tolerances or physical fitting. The 8 mm stroke is an illustrative upper tested value, not measured physical travel. All three proxies were clear when seated. The study leaves the reviewed concept unchanged; evaluate actual dimensions and assembly sequence before deciding on a revised carrier, orientation or clearance.

### Reproduce

Build the exact v0.1.3 source and reference meshes according to its README. Use a separate writable scratch directory (not within the reviewed baseline):

```sh
python3 -B study.py --baseline /path/to/validated/v0.1.3 --work-dir /path/to/separate/scratch > study-replay.json
```

[Exact test source](study.py) and [machine-readable study summary](summary.json) are retained from the independently reproduced candidate; that summary includes its original pre-review status for provenance. Final disposition here: **accepted as provisional isolated research only.** Physical serviceability and sensor thermal behavior remain open; no printing, wiring, purchase or actual fit approval is inferred.
