# Schema-v2 storage sizing, history integrity and backup

**Date:** 26 December 2026  
**Scope:** SC-004 storage, SC-005/006 history and analytics, and resilience. This is a comparable synthetic seven-day fixture, not measurement of Raspberry Pi storage, physical sensor data, or actual service migration.

## Test method

The [earlier schema-v1 evidence](2026-12-25-storage-retention-recovery.md) measured the original archive format. The newer schema adds local-acquisition provenance, clock/source state, a stable run checkpoint, and explicit time-quarantine metadata, so the earlier estimated capacity is not sufficient evidence for the newer version.

The new script `scripts/verify-storage-v2.py` uses the same deterministic original seven-day sensor-value/fault fixture and 60-second nominal cadence; its storage path instead stages and confirms known local acquisitions, prepares clock epochs, writes provenance and state, and advances an observed stable checkpoint. One synthetic individual source timestamp fault and one controlled clock-uncertain round introduce three quarantined raw attempts. The original measurements remain immutable, but their time-uncertain valid values are excluded from numeric aggregates; per-bucket quarantine counts are checked independently. This is a storage-path fixture, not actual wall-clock sensor scheduling or hardware operation.

Reproduce on the reviewed schema-v2 candidate with locked dependencies:

```sh
PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/unit/test_backend_clock_source.py
PYTHONPATH=src python scripts/verify-storage-v2.py
```

The existing `scripts/verify-storage.py` helper is used as the deterministic fixture definition; its standalone original schema-v1 execution belongs to the reviewed older source, not the current v2 storage implementation. The v2 benchmark creates and removes only new temporary databases. Exact script SHA-256 `7249b0dcb7041098519bc1c97f99f1637aecba6f002fb0cf11e947f44d5ab008`; original fixture helper SHA-256 `2edbfa245855553b60f7d1ec7d4f36ca42d4227db528e99cfce3b52d3b976a8f`. Full synthetic JSON report SHA-256 `fa74fd94f040ff4b7b9745612c475cd71d373198985392fd260e441efff2ef06`.

## Observed synthetic results

| Observation | Day 1 | Day 7 |
|---|---:|---:|
| Raw sensor attempts | 2,880 | 20,160 |
| Raw metric rows | 7,200 | 50,400 |
| Null metric values | 103 | 716 |
| Clock-trusted local attempts | 2,880 | 20,157 |
| Time-quarantined local attempts | 0 | 3 |
| Unconfirmed pending attempts | 0 | 0 |
| Main SQLite file bytes | 1,867,776 | 12,648,448 |
| WAL bytes while writer open | 4,177,712 | 4,190,072 |
| Logical allocated bytes | 1,875,968 | 12,693,504 |

The bounded auto-history query produced 500 buckets per sensor series; exact numeric count/min/max/mean and original fault/null semantics matched independently calculated values. Quarantined valid temperature and humidity rows were two DHT22 and one BME280 per metric; one BME280 pressure row was also excluded. Raw rows were retained. Single synthetic day-7 query times were 56.106 ms temperature, 53.701 ms humidity, and 25.122 ms pressure, not on-device or browser timings.

Logical day-1-to-day-7 growth was approximately 1,802,923 bytes/day. Linear projection for uninterrupted identical sampling over 365 days is about **658 MB decimal** (0.658 GB), approximately 23.5% above the earlier schema-v1 projection of 0.533 GB. This assumes identical event mix, schema and indexing and does not measure a year, SD-card performance, other workloads or backup retention. WAL bytes are not multiplied by days. One full backup would require approximately another main database allocation, so actual target free space and sustained growth must be verified before deployment. No automated raw-data deletion is introduced.

The complete synthetic storage-path timing included local epoch operations, two-stage raw/confirmation writes and checkpoints: 2.446 seconds by day 1 and 115.866 seconds cumulatively by day 7. These timings are not directly comparable to the prior append-only benchmark or proof of Raspberry Pi performance; query and checkpoint scalability require separate evaluation before long-term operation.

## Backup and migration-copy check

An online SQLite backup was created while the synthetic source writer remained open with a nonempty WAL. Source and backup passed integrity/foreign-key checks and had exactly equal raw/metadata/settings logical hashes:

- Full schema and logical data SHA-256: `b2995bb8b9a64cdd7a7ab1694d56d1abb02daaf69449ae59e593535bbf00b03c`.
- Raw sample, measurement and settings SHA-256: `fba498695ade004dad62fdd66928706857fb1aba8e9849e888f402e3a26a96ca`.

The restored copy reopened under schema v2, accepted a new independent local sample, and changed no original source rows or metadata. Observed backup time 33.638 ms is a temporary-filesystem observation, not a deployment guarantee.

A separate synthetic 20-attempt/50-metric fixture used the exact prior schema-v1 storage implementation at public commit `17de621d274b6f82e2dec9f43bc259998aedce71`: made an online backup from original v1 code, migrated only a copy, confirmed original raw/settings SHA-256 `3e59d3eba840134bc1cd3179deed37923c812a0c180eda238dd8c241e38181e0` and integrity; the untouched v1 backup reopened using exact previous code and previous code correctly refused the v2 copy. A previous-version rollback therefore needs a separately retained consistent pre-migration backup, never merely changing the schema version flag. Real migration, recovery of later data, actual Pi disk capacity and physical acceptance remain unverified.
