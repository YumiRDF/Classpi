# Public role versioning — school-facing team overview

The public repository publishes the reviewed school project source, public responsibilities, actual registrations and role version names. Private operating instructions and integrity/configuration records live separately with authorized project operators; they are not included in this public manifest. Live private HQ status and personal/project conversations remain separate.

- `agents/manifest.json`: public ID, name, role, parent, membership, public role file/version, reviewed baseline version.
- `agents/README.md` and `agents/` role summaries: public responsibilities.
- `docs/team-rundown-de.md`: generated German overview, actual registered members and separately planned seats.
- `scripts/update_team_rundown.py --write` or `--check`: refresh/check German overview against public roles and reviewed descriptions.
- `scripts/validate_roster.py`: verifies public schema, unique IDs, parent relationships, public role version labels and generated overview. Private baseline integrity is validated privately; this public checker does not expose internal configuration.

Keep roles and parent identities stable through version changes; use reviewed versions and retain historical members with the appropriate membership state. Never represent planned seats as actual workers or public roster as real-time activity. Public documentation must remain reproducible and free from private operating configuration, personal data and private status records. Product candidate and owner-approved checkpoints remain distinct, see [release checkpoints](release-checkpoints.md).
