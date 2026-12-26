# Combined collector / MQTT clock and shutdown verification

26 December 2026 · Independently reviewed software source, synthetic verification only.

The isolated publisher and collector studies use a shared validated wall/monotonic clock observation, retained local-acquisition epoch, immutable feedback and atomic epoch admission. The collector revokes current authority before a failed or delayed durable alarm write, signals a newly committed generation untrusted, and requires a fresh continuously valid recovery interval. Archived/replayed data, duplicates and obsolete or unusable samples cannot masquerade as fresh raw publications. Local sensor independence, original timestamps, quality/history/backup and simulated caution indications remain separate from optional integration connectivity.

Two shutdown issues were identified during review of the initial combined candidate: an interrupted stop could reopen admission, and normal quiescence could misclassify independently observed clock revocation as intentional shutdown. The corrected version closes admission terminally, retains the first atomic pre-revocation state, and refuses false clean recovery certification. Valid work that overlaps before the admission gate closes is not covered by the terminal guarantee. Already-claimed transport operations cannot be recalled; no exactly-once disconnect-callback guarantee is claimed.

Independent verification of the corrected source: both Python 3.12 and 3.13 passed 171 focused and 347 full tests plus 24 subtests; 12 Node regression tests. Fifty additional clock-failure cases and both receiver lifecycle counterexamples independently reproduced and passed. Raw data and prior acknowledgement history were preserved. All external transport in these tests is fake; no actual MQTT broker, network, Raspberry Pi, sensor, GPIO, school configuration or production migration was exercised. Application mode remains mock-only and optional integrations default off. The exact school broker namespace/configuration, actual target clock/transport and physical acceptance remain separate requirements.

Reproduction with locked dependencies:
```sh
PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider -s tests/unit/test_collector_mqtt_handshake.py tests/unit/test_mqtt_shutdown_seam.py
PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider -s tests
node --test web/tests/logic-test.cjs
```

This document confirms source-level synthetic acceptance only. It does not certify the school connection or an installed system.
