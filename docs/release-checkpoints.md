# Owner checkpoint and reviewed development candidates — v1.2

A checkpoint is the exact reproducible state the human owner explicitly accepted. A development candidate may be reviewed by Kiwi and integrated autonomously without being owner-approved. No existing tag or SHA is asserted to be owner-approved here until an actual decision identifies it.

## Track both lines of work

- Preserve the last explicitly owner-approved Git tag and exact commit, runtime/dependency versions, applicable role manifest/version and HQ source/deployed version or reviewed export. Record the approved scope, date, verifier and reproducible instructions. Retain the prior checkpoint rather than moving its tag; inspect tag/commit identity before use. If no owner-approved combined checkpoint is verified yet, record it as unestablished and keep reviewed development candidates distinct.
- Every candidate has a unique version/ID and exact source SHA or versioned artifact digests (including role/runtime/HQ changes as applicable). Preserve source, dependency lock, relevant config schema and approved public-safe documentation, not secrets or live private data. For HQ record precise deployment/version and rollback reference, separately from the classroom product.
- Kiwi may approve and merge routine, reversible, authorized in-scope improvements after independent QA, affected-team review and privacy/safety checks. No forced updates, unapproved hardware, external changes, credential or permission expansion. No tag claiming owner approval without an actual explicit approval. Owner-dependent decisions are individually escalated via Kiwi as the sole point of contact.

## Required concise candidate rundown

| Field | Record |
|---|---|
| Candidate identity | ID/version, exact commit and affected role/runtime/HQ version or artifact; prior checkpoint |
| Changed / why | Concrete changes, required or stretch benefit, affected requirements/interfaces, classification (major/minor/editorial) |
| Evidence and review | Exact test/observation, environment, reviewer, actual result, version, mode and acceptance criteria; record objections, blocked tests and unresolved acceptance |
| Limits and impact | Known unverified scope, user/teammate/thermal/data/runtime/HQ impact, permissions and dependencies |
| Rollback | Reproducible previous reviewed source/environment, compatible state/config/backup checks, safe revert and rollback smoke check; no unapproved state replacement |
| Owner-dependent choices | Specific essential decision, options/impact and required owner confirmation; `none` when appropriate |
| Disposition | Kiwi-reviewed candidate / returned / pending owner decision / explicitly owner-approved checkpoint, with distinct date and approved scope |

## Practical integration and recovery

1. Work on an isolated branch or bounded file set, pin exact tested inputs, run independent checks and review the diff/rundown. Keep release and mock/physical evidence separate. Assess effects on previously approved behavior.
2. Before merge ensure affected roles actually reviewed it; unresolved material objections or blocked safety tests remain pending. Integrate authorized reversible changes with recorded Kiwi decision; publish only sanitized reviewed files. Keep private logs/photos/credentials and live HQ state separate.
3. When the owner explicitly approves a specific checkpoint, record that decision/scope and exact artifacts, create a uniquely named immutable checkpoint tag through Kiwi, verify tag resolves to reviewed commit, preserve any corresponding private HQ/version reference. Do not retroactively label an earlier candidate owner-approved. A decision approving one feature is not approval of unrelated changes.
4. If a candidate fails, return it to its owner or revert to the appropriate reviewed source, verify it, and follow [controlled Pi update/recovery](../deploy/README.md) for actual service/state changes. Restore only compatible state from reviewed backups after any necessary authorization. Do not overwrite the data of a functioning deployment merely to demonstrate rollback.

A private project communication/access candidate is a separate consequential change. See [project-channel policy](project-channel-policy.md). Candidate rundown must distinguish policy documentation, implemented feature, independently tested access isolation and actual deployment; verify actor/thread/task scope, authorized context assembly, genuine worker response/queued behavior, privacy, rollback and separately approved identity/invitation. Policy document approval alone cannot deploy code, grant access or establish actual teammate participation.

## Scoped visual approvals and release ledger

Maintain the public-safe [reviewed release and scoped approval ledger](release-ledger.md), recording artifact/commit, verification source, exact approved feature boundary and separate unresolved gates. User-confirmed visual layout may establish a scoped design checkpoint for that map only; retain the exact approved visual artifact, distinguish it from independent browser/functional acceptance, and never broaden approval to authentication, chat, software or physical product. A verified scope-specific approval is not automatically a tagged combined release. Any actual tag is recorded only after Kiwi verifies it.
