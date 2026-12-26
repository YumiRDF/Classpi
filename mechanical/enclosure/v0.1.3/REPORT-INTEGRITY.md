# Report-integrity validation — v0.1.3

A valid digest or saved pass label alone must never qualify a contradictory report. These inspectable source checks enforce:
- Unique JSON keys and finite numeric values, including rejection of nonfinite literals and exponent overflow; exact normalized expected fields/types instead of boolean-as-integer substitutions.
- Topology evidence independently remeasured from the bound mesh bytes: exact triangle metrics, closed connected shell, zero reported topology defects, positive finite signed volume, expected bounds/extents and accepted canonical geometry.
- Empty static intersection reports require observed integer zero triangles, zero signed volume, the observed OpenSCAD empty-object return code, exact source-derived comparison identities/pose or plug geometry and matching manifest binding. Local sensor-pose summaries are also checked.
- The generated preview's manifest binding and PNG integrity are checked.

mutation-regression.json contains the observed example failures for changed source/manifest/reports, including intentionally contradictory positive intersection metrics with an otherwise unchanged success label/digest, altered topology metrics, duplicate keys and nonfinite numeric fields. These deliberate negative-test mutations were rejected; they are not actual geometry defects in the accepted concept.

This is report consistency and actual mesh topology remeasurement, not cryptographic proof that a reported CSG computation occurred. Independent fresh CGAL reproduction remains mandatory. Physical fit, thermal performance, printer-specific slicing and wiring remain unverified.
