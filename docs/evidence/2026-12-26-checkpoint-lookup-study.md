# Storage checkpoint lookup performance study

**Date:** 26 December 2026  
**Study v0.1.0 · SC-004 / resilience · synthetic research only.** Exact reviewed public source `f0239d022e87882cff4a29a7ecd3cba2dba31c48`, storage SHA-256 `8b8f02d037299979c52d37bf3acab78a85622c844edbcc730a1f44113be0eb34`. This study does not change application source, schema, live database, sensor timestamps, broker or Raspberry Pi. The optional index is created only inside disposable experimental SQLite files.

## Objective and alternatives

A stable checkpoint records the greatest sequence of an actual local acquisition, including pending and quarantined raw samples. Archive/import/replay records must never advance it. The original query finds the maximum local sequence by joining raw records to provenance and filtering mode; the existing source/time indexes do not order the combined mode by sequence, so the query may scan the entire matching history.

The study compares four paths:

1. Exact existing storage query (maximum sequence join).
2. Existing source-sequence index, one reverse lookup per registered sensor.
3. Additional experimental `(mode,seq)` index and reverse lookup.
4. Existing source-sequence index with **indexed range seeks over actual historical source IDs**, then one reverse local lookup per encountered source, rather than a full distinct-source scan or relying on today's sensor registry. No added index.

The three alternatives are test-only subclasses that change only the lookup within the isolated study; the accepted application implementation is unmodified. All paths use the same seven-day synthetic raw fixture, local provenance staging/confirmation, checkpoint transactions, settings changes, three controlled time-quarantined attempts, history verification and open-writer SQLite backup/independent restored-copy append from the prior schema-v2 study.

Reproduce with reviewed locked dependencies:

```sh
PYTHONPATH=src python scripts/study-checkpoint-edge-cases.py
PYTHONPATH=src python scripts/study-checkpoint-lookup.py
```

Exact script SHA-256: main `0cf902790a98949b7b49b5d1bf4a5a3cfd2d316ebf20cb8f101bdb5215fc43aa`; edge `0259ec214804c26b8c9e50f1d7d95acc916c46a83c3f6ff193817e12b9d8e15e`; full synthetic JSON report `7140200e246c0eb75db402478ae82ace692d9f451d51373d3c6a8e9f3de3c1ad`. Runs create and remove only newly created temporary synthetic databases, no runtime service.

## Observed comparable seven-day results

Python 3.12.16, SQLite 3.55.0; isolated cloud computer, warm single-query timing (median of eleven repeats without progress callback). VM progress callbacks run every 100 virtual-machine instructions; zero callbacks means fewer than 100, **not zero database work**. Entire path runtime includes synthetic fixture creation, clock/checkpoint operations and transaction writes. These are comparison observations, not actual Raspberry Pi performance guarantees.

| Path | Local sequence | Logical bytes, day 7 | Full storage path elapsed (s) | Median final lookup (ms) | VM callbacks ×100 |
|---|---:|---:|---:|---:|---:|
| Original | 20,160 | 12,693,504 | 125.596 | 11.357358 | 1,612 |
| Existing index, registered-source lookups | 20,160 | 12,693,504 | 66.436 | 0.006439 | 0 |
| Extra mode-sequence index | 20,160 | 13,041,664 | 66.466 | 0.002774 | 0 |
| Existing index, actual-source range seeks | 20,160 | 12,693,504 | 66.620 | 0.012169 | 0 |

All four retained 20,160 raw attempts, 50,400 metric rows, three quarantined attempts and zero pending; exact bounded numeric history and explicit quarantine counts matched. Raw data and settings SHA-256 `fba498695ade004dad62fdd66928706857fb1aba8e9849e888f402e3a26a96ca`, canonical raw plus clock/source/run/provenance metadata hash `ae4a5c58209be560f45a71d23345663aadf897c76927dc0ec4dcc6e44380e679` matched all four. Independently within each path the online backup retained the full schema/data hash and integrity, and an append to the restored copy changed no source data. The extra index added 348,160 logical bytes in the seven-day fixture and showed no meaningful full-path runtime improvement over the zero-added-index alternatives in these runs.

## Mixed database and archived records

A disposable copy included 10,000 synthetic archive-only rows followed by two local records for a separately tagged test mode, and a 60,000-row archive tail interleaved between the two modes (older/future synthetic UTC times). Both modes are test records, not live acquisition. All lookup variants returned identical expected local sequences: original mock mode 20,160 and second test mode 30,162. Archive-only mode correctly returned zero. Overall mixed database retained 90,162 raw attempts and 225,405 measurements (20,159 trusted local, three quarantined local, no pending); state hash was unchanged by the trial index.

Before the extra experimental index, actual-source seeks took median 16.211419 ms / 1,501 callbacks in the mock-tagged mode, 18.683300 ms / 1,500 callbacks in the second test mode, compared with original 27.372893 ms / 3,113 callbacks and 23.929023 ms / 2,001 callbacks. A long trailing archive still requires inspection: this is **not constant-time**. The mixed experimental index added 1,482,752 logical bytes and offered no substantial advantage in this archive-tail case. A separate edge fixture proved latest quarantined and pending local sequence still counts, arbitrary archived future time does not, duplicate identity cannot advance, invalid unregistered source is rejected, and an orphan staged raw row retains its sequence while becoming quarantined upon reopening the verified backup.

The first development study run completed the seven-day variants but returned at the final mixed integrity assertion because a helper expected tuple rows and received SQLite row objects. No database corruption was established. The corrected study used a read-only tuple-row connection, reran every path and passed the mixed integrity and foreign-key checks. This note reports the corrected complete run.

## Recommendation and limitations

Prefer the zero-added-index actual-source range-seek lookup for a separately reviewed implementation candidate. It preserves current and future actual historical source ordering without introducing storage/schema overhead, and cut the observed seven-day synthetic storage path by about 47%. The small extra cost over the registered-source variant avoids assuming today's registered source list always describes historical local contexts. If substantial archive tails become a normal operational workload, reevaluate lookup bounds rather than claiming this approach constant time.

No optimization has been installed or merged. Independent review, exact parity regression, actual target performance, and approval of any application change remain separate. The study does not establish real Pi capacity, actual sensor/network behavior, production migration or school release.
