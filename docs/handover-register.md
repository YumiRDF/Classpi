# Design handover register — 25 December 2026

All acceptances below concern design artifacts and fixture-document consistency only. No product, physical Pi, school broker or release acceptance is implied.

| ID | Version | Sender | Receiver decision | Integration |
|---|---|---|---|---|
| KOY-001 requirements matrix | v1.0 | Koyori | Kiwi, Hotaru, Shigure, Kohaku, Kazane, Ritsu accepted | Accepted |
| HW-CONTRACT-001 sensor contract | v0.2 | Hotaru | v0.1 returned by Shigure for mock/live enum and nullable row persistence; v0.2 corrected, Shigure and Ritsu accepted exact revised file | Accepted |
| API-CONTRACT-001 | v1.0 rev1 | Shigure | Kohaku and Ritsu explicitly accepted; Hotaru aligned sensor/LED and Kazane validated integration sections; Kiwi accepted overall design | Accepted |
| UX-DESIGN-v1.0 | v1.0 | Kohaku | Shigure, Kazane, Ritsu, Koyori accepted; Kiwi accepts design | Accepted |
| INT-H01 | v1.0 | Kazane | Shigure, Kohaku, Ritsu explicitly accepted | Accepted |
| QA-PLAN-001 | v0.2 | Ritsu | Kiwi accepted; Kohaku acknowledged QA gates; Kazane mapped integration tests; all roles will use commit-specific verification | Accepted design |

Key revisions: `mode=mock|live`, retain invalid/unavailable null measurement rows, aggregate/publish valid finite numbers only; simulated LED command enum distinct from mock mode; fail-safe desired yellow with explicit degraded/stale/unavailable quality; write status never verifies actual LED color; weather and MQTT independent of local collector. Operator settings writes disabled until secure approved access is configured.

The exact contract files are tracked alongside this register. Any further shared contract revision must be reviewed before integration.
