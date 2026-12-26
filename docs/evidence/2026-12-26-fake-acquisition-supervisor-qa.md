# Independent fake acquisition supervisor verification

**26 December 2026 · HW-SUG-006 · SC-001, SC-004, SC-006, SC-010.** Accepted exact v0.1.3 software source, synthetic verification only. The optional supervisor is supplied by explicit in-process cooperative fake adapter injection; default mock collection is unchanged. No real sensor, physical release, Pi, GPIO, external provider/broker, deployment or finished-product acceptance was exercised.

## Findings and correction

A held simulated DHT reading in the earlier collector could delay startup, further BME readings and shutdown. Independent actual-app tests confirm that the optional fake supervisor permits independent BME cadence, retains original source/attempt/time/epoch identity, and distinguishes a logical result or timeout from explicit cooperative ownership release. Stale or unavailable input does not imply a fresh green recommendation. Late, wrong, unusable and out-of-window samples cannot become current offers; original raw history is preserved, including quarantined raw and normalized null timeout. Cancellation does not establish physical resource release.

Three preceding candidates were independently returned and remain historical:

- Repeated cancellation could let an old admitted application operation outlive its state-directory ownership. The correction retains exclusive state until real application drain and store closure, seals admission, and rejects queued late results.
- A canceled startup could resume through ordinary failure fallback if its held startup operation subsequently failed. The correction preserves cancellation after actual drain and cleanup; no fake acquisition or raw row is created by that canceled startup. Normal uncanceled failure fallback remains available.
- An explicitly released but failed actual confirmation after raw staging could falsely certify a durable clean run and advance the safe sequence past the unconfirmed raw row. The corrected supervisor distinguishes drained cooperative ownership from successful application execution. Independent actual temporary-database tests with zero, one and two direct cancellations show the failed run remains unclean at its prior safe sequence, rejects direct clean finalization, preserves the original raw record and enters interrupted-run quarantine on the next startup. A normally drained, successful fake run still records clean.

A caught storage confirmation error can also leave an unresolved staged context despite successful scheduler drain. The explicit fake path now guards periodic and final checkpoints against unresolved same-mode context **inside the same writer transaction**. Other-mode pending context does not block the current mode; actual resolution allows advancement. The prior default checkpoint path performs no additional pending scan, and the schema and indexes are unchanged. Shared unresolved storage may block further fake admission at the checkpoint boundary until controlled recovery; no automated repair or new long-tail performance assurance is claimed.

## Verification and reproduction

Exact v0.1.3 author candidate manifest verified 17/17; SHA-256 `755e1cda8fb0d40e35f4c99b54df9bfa3d74b0f843effe00917c1a8f3950b930`. Python 3.12.16 and 3.13.5 independently passed **66 focused, 413 full tests plus 24 subtests each**, and **12 Node** regression tests. Additional independent replays corrected all three returned cases, including held startup LED, repeated cancellation with/without an application lock, and zero/one/two cancellation failure after actual staging. Further probes confirmed capture-window and invalid-monotonic raw quarantine, receipt-time deadline/null handling, normal clean shutdown and checkpoint transaction/mode/default isolation. Prior default, history, checkpoint, migration, backup, clock and fake publisher regressions passed.

With reviewed locked dependencies from the exact selected source:

```sh
PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider -s tests/unit/test_acquisition_supervisor_lifecycle.py tests/unit/test_fake_acquisition_contract.py tests/unit/test_fake_checkpoint_guard.py
PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider -s tests
node --test web/tests/logic-test.cjs
```

The bounded cooperative fake-release grace is separate from actual application drain. No hard deadline is asserted for arbitrary blocked database, LED or physical I/O, and an admitted blocked operation must retain the original state ownership. This document confirms exact source-level synthetic acceptance only. It does not certify real driver selection or physical release, actual Raspberry Pi installation/reboot/recovery, measured indoor conditions or emitted LED colors, school broker/provider connectivity or final school delivery.
