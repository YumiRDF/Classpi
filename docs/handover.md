# Handover protocol — v1.7

A handover is a reviewable transfer of a defined deliverable, not a notification that work is "done." The sender owns the artifact until the receiver accepts it. Kiwi integrates and resolves disputes.

## Required handover record
```markdown
## Handoff ID — title
From: <agent>  To: <agent(s)>  Status: proposed / under review / accepted / returned
Requirement IDs:
Artifact: <repo path + branch/commit SHA; or explicit design version>
Contract: <inputs, outputs, types, units, timing, error and stale behavior>
How to run/review: <commands or reproduction steps>
Evidence: <test name, environment, date, actual result; simulated vs physical>
Open decisions/blockers: <explicit list or none>
Learning: <relevant lesson IDs applied; new material actual outcome and repeat/avoid rule or none>
Risks/limitations: <explicit list or none>
Receiver acceptance: <name, status, date, checks performed>
```
1. Sender prepares an isolated branch/commit and runs its owned tests. Report handoff to Kiwi and the receiving role with the record.
2. Receiver reviews the exact artifact and contract, reproduces relevant checks, and accepts or returns it with a specific issue/required change. No silent acceptance.
3. Kiwi resolves cross-team disagreements and approves a verified merge. Follow-up fixes repeat the handoff; update the version and preserve evidence.
4. Any shared contract change is proposed before implementation; affected roles acknowledge it. Update versioned instructions if behavior changes and record rationale.
5. Status dashboard: sender becomes reviewing when handed off; receiver becomes reviewing/working based on actual task. Waiting/blocked includes what is needed and who owns resolution. Done means observed acceptance, not merely code written.

## Integration map
| Sender | Receiver(s) | Artifact / contract | Acceptance |
|---|---|---|---|
| Koyori | All, Kiwi | Requirements matrix, stable IDs and success gates | Every mandatory requirement has an owner and measurable check |
| Hotaru | Shigure, Ritsu | Sensor adapter and raw metric contract; wiring, LEDs, mock fixture | Shigure can ingest independent valid/fault samples; Ritsu tests GPIO commands and owner-observed LED separately |
| Shigure | Kohaku, Kazane, Ritsu | Versioned REST schema, event/sample contract, data fixtures, ventilation decision ID | UI renders fixtures; Kazane maps raw metrics; QA tests schema, freshness, thresholds and persistence |
| Kazane | Shigure, Kohaku, Ritsu | Weather cache/status, raw MQTT publisher, LAN access contract | Local monitoring survives disconnected services; correct broker fixtures and weather states |
| Kohaku | Shigure, Ritsu, Koyori | Frontend build, UI states, accessibility and demo route | API compatibility, mobile/desktop smoke tests, stale/error handling, clear mock/live label |
| Takumi | Hotaru, Ritsu, Kiwi, Koyori | Editable mechanical CAD, dimension/assumption ledger, clearance/thermal/mounting plan, export and geometry evidence | Hotaru reviews electrical clearance and safe module mounting; Ritsu independently reviews exact exports and physical acceptance plan; Kiwi coordinates all physical print assignments to the authorized human teammate, with reviewed printer/profile/filament, safety and fit gates. The owner handles wiring and may measure/dry-fit after review; Ritsu accepts actual evidence. No fit proven from a photo or render. |
| Ritsu | Kiwi, all, Koyori | Commit-specific CI and hardware acceptance, deployment and rollback | Kiwi sees reproducible pass/failure and untested items; returned failures assigned to responsible lead |
| Kiwi | Koyori, project owner | Reviewed release and verified evidence | Demo checklist, clean README, sanitized AI logs, public-release safety review |
| Koyori | Kiwi | Final submission readiness and missing evidence | Every requirement mapped; separate simulation/physical verification; no secret leaks |

## Blocking decisions
No individual may invent teacher broker details or group ID, conflate GPIO-write success with physical illumination, publish unknown sensor capabilities, claim a mocked result as hardware evidence, or silently change shared API fields. Escalate to Kiwi with a proposed resolution. Kiwi asks the project owner only when no safe independent progress is possible.

At candidate integration distinguish Kiwi-reviewed development acceptance from explicit owner approval, record the concise candidate rundown and retain reproducible rollback. See [release checkpoints](release-checkpoints.md).

Each worker reads the current [engineering contracts index](engineering-contracts.md) and canonical interfaces before work. Half-hourly independent review and separate all-hands reconcile actual proposed/accepted changes, affected receivers' acknowledgments/objections, versions and acceptance/rollback criteria. Report no-change or deferred/blocked honestly; version and distribute agreed interface and role changes before changed behavior. Planned seats are not receivers unless genuinely recruited.

At each actual handoff read applicable [lessons learned](lessons-learned.md). Report genuine material positive, returned/failed or corrected outcomes, exact evidence/mode/version and any repeat/avoid rule; record no new lesson when unchanged, preserve prior failures and append corrections. Koyori maintains the sanitized register; Kiwi routes changed rules to affected reviewers before changing behavior. Subordinate lessons route through their head; no private identities/chats or untested claims.
