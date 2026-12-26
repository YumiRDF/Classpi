# Checkpoint lookup implementation candidate v0.1.0

26 December 2026 · Isolated implementation verification; independent acceptance and integration pending. The [previous research](2026-12-26-checkpoint-lookup-study.md) and [independent research check](2026-12-26-checkpoint-lookup-independent.md) remain unchanged.

## Change

The sole runtime source change is `Storage._last_local_seq_unlocked` in `src/smart_classroom/storage.py`. It enumerates actual recorded source IDs in the requested mode with range seeks on the existing `(mode,sensor_id,seq)` index; for each source it seeks the newest row joined to `sample_context`, then returns the greatest sequence, or zero when no local context exists. This is equivalent to the original `COALESCE(MAX(s.seq),0)` without a normal full local-history MAX scan. Recorded source IDs, not this release's source registry, are required for older source records. Pending and quarantined local context still counts toward the checkpoint window; archive-only rows without local context never advance it. The two existing callers retain their same serialized writer transaction including rollback on query failure. No new index, schema, migration, API, raw timestamp/sample, provenance, collector, MQTT or weather behavior changes.

Implementation parent: public commit `6e0a63750f9579f4888cb73be7c1d41e1e1dd00a`. Other ongoing documentation/CAD changes are outside this isolated candidate and must be retained during integration.

## Reproducible author verification

With locked dependencies, from this isolated checkout:

```sh
PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider -s tests/unit/test_checkpoint_lookup.py tests/unit/test_backend_storage.py tests/unit/test_backend_clock_source.py
PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider -s tests
PYTHONPATH=src python -B scripts/verify-storage-v2.py
ruff check --no-cache src tests
ruff format --check --no-cache src tests
node --test web/tests/logic-test.cjs
```

Python 3.12.16 and 3.13.5 both passed 32 focused and 196 complete tests +24 subtests; 12 Node checks, Ruff and diff checks passed. Five new tests exercise actual production lookup vs original SQL, mode isolation, future/old archive tails, duplicate/unknown runtime input rejection, pending/quarantined/trusted context, hypothetical historical source IDs and nonstandard historical sequence aggregation, actual begin/checkpoint/interrupted recovery, online backup+copy append without source change, real SQLite authorization failure during the second sequence lookup and rollback of existing caller transactions, existing index and long mixed tail parity. A development authorizer fixture initially denied an implicit join column SQLite did not report; corrected it to deny the actual `samples.seq` read, and observed rollback in final tests.

Actual unchanged synthetic seven-day storage benchmark against **the new implementation**: 20,160 raw samples /50,400 metric rows /716 null, 20,157 trusted +3 quarantined, zero pending, identical 12,693,504 logical bytes and 658,139,819 B conditional annual projection; all deterministic prior benchmark JSON values identical (only elapsed timings differ). Online source/backup logical hash `b2995bb8b9a64cdd7a7ab1694d56d1abb02daaf69449ae59e593535bbf00b03c`, raw hash `fba498695ade004dad62fdd66928706857fb1aba8e9849e888f402e3a26a96ca`, source unchanged after independent copy append. This run's storage-path time 69.699 s (previous original-query synthetic run 115.866 s; separate runs/environment contention may vary). It is consistent with the separate research and independent research comparison, not a measured real Pi speedup. History values/counts and quarantine metadata exactly retained; history query times vary and are not the target of this change.

Actual-method separate disposable probe: 6,000 mixed local rows across three historical source IDs, followed by 12,000 archive-only rows across four IDs. Original/optimized sequences 5999 mock and 6000 live in both cases. Before archive tail, the old/new SQLite VM progress callbacks (every 100 instructions) were 240→0 mock and 240→1 live; ten-run query medians 1.073→0.012 ms and 1.137→0.012 ms. With archive suffix, callbacks 540→301/302, medians 2.697→1.669 ms mock and 2.756→1.521 ms live. Query plans use the existing covering source-sequence index for distinct-source seeks and the existing sample-context primary-key index for local membership. Long archive suffixes can still scan; no constant-time or general history query performance claim.

All verification is synthetic/disposable local SQLite. No actual Pi, physical sensors, service, network or deployment was changed or tested. Independent review of this exact implementation is required before publication; no actual database migration or index creation is involved.
