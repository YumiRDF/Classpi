# Worker versioning and GitHub oversight — v1.9.0

The public GitHub repository is the source of truth for the reviewed organizational structure and behavior baselines. The private Mission Control dashboard mirrors actual runtime reports; it is not a fake substitute for Git history.

## Files
- `AGENTS.md`: team-wide behavioral baseline, semver.
- `agents/manifest.json`: machine-readable roster: stable ID, display name, parent, role, instruction file, instruction version and SHA-256, membership state and requested model/effort.
- `agents/README.md`: human-readable hierarchy and links to role baselines.
- `agents/<role>.md`: independently versioned worker role instructions.
- `agents/subagents/<head-id>/<worker-id>.md`: scoped subordinate instruction record and parent; only created when a real worker is launched.
- `docs/team-changelog.md`: dated owner/overseer decision and rationale for every roster or behavior change.
- `scripts/validate_roster.py`: checks stable IDs, valid parent links, no cycles, instruction version/hash consistency, no missing role files, and exact generated German partner overview.
- `docs/team-rundown-de.md`: public beginner-friendly German team overview; `scripts/update_team_rundown.py` regenerates/checks it from the roster, planned seats and explicitly reviewed translations. New or changed roles/versions require reviewed descriptions; no live state or private information.

## Version rules
Use MAJOR.MINOR.PATCH. Major = incompatible responsibilities, permissions or contract change; minor = additive responsibility or behavior rule; patch = clarification without new authority. Team-wide policy changes bump common baseline; only affected worker instruction versions need bump for role-local changes. Initial migration: common baseline and each head `1.8.0`; previous v1.x records remain historically valid. Keep stable IDs when names change. Never delete a retired worker's historical record; mark membership retired and note reason. A subordinate has its own version from 1.0.0.

## Change process
Propose change in an isolated branch or reviewed change set, edit relevant Markdown and manifest, record in changelog, run roster validation, review affected head and Kiwi, then commit with clear message. Record exact commit and instruction hash. For new subagent, verify actual launch, assign scoped instructions and add parent mapping; for behavioral changes, distribute new baseline before further tasks. Never publish private activity details, credentials, personal information or private Site URL in GitHub. Live work states and owner action board stay in Mission Control; GitHub records membership, version and reviewable source only.

Versioned role and roster changes form part of a candidate rundown. Keep the last explicitly owner-approved tagged checkpoint reproducible separately from Kiwi-reviewed development candidates; a changed role digest is not itself owner approval. Follow [release checkpoints](release-checkpoints.md).
