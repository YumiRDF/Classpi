# Measurement history, source faults and clock integrity

**Date:** 26 December 2026  
**Scope:** SC-001, SC-003, SC-004, SC-005, SC-006, SC-007 and resilience requirements. Synthetic local mock verification only; not a Raspberry Pi deployment, physical sensor/LED measurement, external broker test, or certification of absolute time synchronization.

## Finding and correction

A controlled clock rollback could leave a numerically later, now-future stored reading selected after newer actual acquisitions and a restart. A separate invalid adapter response after a good reading could leave the old value presented as healthy although the ventilation decision correctly changed to caution.

The correction retains original raw measurement values, IDs, units and UTC timestamps. Only a confirmed actual local acquisition in a trusted clock epoch can update current source eligibility. A malformed response records the source fault without inventing a measurement. Clock-quarantined raw rows remain inspectable evidence in SQLite, are excluded from time-based numeric aggregates, and are explicitly counted in the additive history metadata. A stable clock interval actually observed within the running process, not merely elapsed time while stopped, is required before fresh current data can recover. A durable active-run marker/checkpoint handles the latest unresolved acquisition window after an interruption; normally drained shutdown explicitly closes it. Earlier checkpointed history is retained.

Safety tests additionally inject clock changes before and after a raw commit and confirmation, an unsuccessful quarantine write followed by process interruption, and a clock jump while a simulated LED command waits for its serialization lock. The correction prevents a new unsafe green command or offer under the tested uncertainty; a message offered before a later anomaly cannot be recalled.

## Verification

The reviewed backend-only candidate passed independent and developer synthetic tests on Python 3.12 and 3.13: 20 targeted cases and 166 full-suite tests plus 24 subtests. The fixtures use injected clocks, simulated sources/LED, and disposable SQLite state. Assertions exercise immutable raw rows and IDs, independent sensor behavior, source faults, archive/replay isolation, explicit history quarantine/gaps, orderly restart/unclean recovery, and a simulated v1 schema backup/migration. This does not certify actual future production database migration or physical release.

Reproduce with locked development dependencies:

```sh
PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/unit/test_backend_clock_source.py
PYTHONPATH=src python -m pytest -q -p no:cacheprovider
```

The accompanying weather-cache correction is independent, uses synthetic provider responses, and does not participate in classroom ventilation. The backend and weather sources were integrated without runtime source edits into public source baseline 5ff675ca749f09637d7b87f210688677d7dd71e0. Combined synthetic Python 3.12.16 regression: 179 tests passed plus 24 subtests; source lint/format and eight existing Node logic tests passed. These existing UI tests do not certify new field consumption. The older storage sizing script and 25 December benchmark describe schema v1 at their original reviewed commit; a schema-v2 storage-growth measurement remains separate. German/English dashboard consumption of the additive fields, physical hardware, actual clock synchronization, mobile and authorized classroom network verification remain separate gates. No production service, database or external provider is changed by these fixtures.
