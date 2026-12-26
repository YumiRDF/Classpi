# Independent verification: synthetic checkpoint lookup study

26 December 2026 · Research only, not a production change.

The complete [checkpoint lookup study](2026-12-26-checkpoint-lookup-study.md) was independently rerun. All deterministic results matched: 20,160 raw attempts, 50,400 metric records, three quarantined attempts, raw and provenance hashes, history values, online backup integrity and unchanged original data after a separate restored-copy append.

On the independent isolated run, the same seven-day storage path took 117.619 seconds with the original query and 67.043 seconds with actual-source range seeks (about 43% less elapsed time), with unchanged 12,693,504 logical bytes and no new index. The mixed archive stress fixture returned the correct local sequences and did not advance on archive-only input. A separate historical-source fixture also demonstrated why relying on the current sensor registry can miss earlier sources.

The zero-added-index approach is recommended for a separate implementation candidate. Long archive suffixes still require scanning, and timing is specific to the synthetic test environment. Actual Raspberry Pi performance, physical measurement and deployment remain unverified. No application source or database schema was changed by these scripts.
