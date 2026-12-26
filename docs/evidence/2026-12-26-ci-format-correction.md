# CI format-only correction and versioned offline fingerprint helper succession

26 December 2026 · Development candidate v0.1.1, review and exact CI pending. Base is the isolated CI-scope candidate `ed0ac3d97b3ca71e874084877b972189ea9ef11c`, not an approved deployed release.

GitHub [candidate run 49](https://github.com/YumiRDF/Classpi/actions/runs/51927503388) on the same SHA passed the exact 11-file frozen mechanical integrity check and Ruff lint on both Python 3.12 and 3.13. Both jobs emitted identical complete Ruff formatting diffs for exactly three Python files (146 other files reported already formatted); the mock pytest step was skipped. The changes here reproduce those exact formatter edits. Static syntax and AST comparisons are not a new running formatter or application test result. The exact historical mechanical exclusions and integrity gate are unchanged; no additional files are excluded.

## Historical storage evidence versus current formatter revision

The independently reviewed [synthetic schema-v2 storage evidence](https://github.com/YumiRDF/Classpi/blob/f0239d022e87882cff4a29a7ecd3cba2dba31c48/docs/evidence/2026-12-26-storage-v2-verification.md) remains historical. Its original script SHA-256 `7249b0dcb7041098519bc1c97f99f1637aecba6f002fb0cf11e947f44d5ab008` is unchanged at that pinned source. The active `scripts/verify-storage-v2.py` formatting-only successor SHA-256 is `58a8fd09211eaab0591ce83476905a32bb55fdda50a50b05a8ab96942022363d`: the 12 reported format blocks were applied and the complete Python AST is identical to the original. No benchmark was rerun and no new storage, migration, backup or physical result is asserted.

## Versioned offline fingerprint helper

The exact previously independently accepted [v0.1.0 helper and reference](https://github.com/YumiRDF/Classpi/tree/ff0cb51161c65b550cc79f41d5d847cd27c15be9/tools/frontend-fingerprint-v0.1.0) remain available by immutable commit and historical path. The current active directory becomes [v0.1.1](../../tools/frontend-fingerprint-v0.1.1/README.md), so the prior source version is not silently rewritten. The formatter changes its two Python files without changing their AST; the only additional source change separates the v0.1.1 report helper identity from the unchanged v0.1.0 reference identity. The reference JSON and synthetic fixture builder are byte-identical to prior accepted sources, and the canonical reference digest and pinned nine frontend assets are unchanged. Historical test results belong to the immutable prior version. No actual saved Pi response capture, network request, target installation, device, sensor or LED verification is implied.

Exact candidate branch CI on both Python versions must pass the unchanged frozen-source integrity gate, Ruff lint, Ruff formatting, mock pytest and report steps before promotion. Source/target/backup and actual classroom acceptance remain separate.
