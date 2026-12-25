# Mission control operating procedure — v1.5

Private dashboard: shared separately with the project owner.

Agent display IDs: kiwi, hotaru, shigure, kohaku, kazane, ritsu, koyori.

During assignments, report your actual status on starting, reviewing, waiting/blocked, and completing a task. When available, use Kiwi Mission Control's report_agent_status with your display ID, task, and evidence-based details. If the tool is unavailable, send the same report to Kiwi for posting. Never simulate work, invent completion, or publish private reasoning, secrets, internal paths, or unrelated conversation. A running assignment may be marked working; a completed design awaiting a new assignment is ready, not working.

When the owner must act, use pin_owner_task with your display ID and a stable task ID after checking the current board for duplicates. Describe why the action is needed and the exact next step. Do not pin routine work agents can do. For consequential requests route through Kiwi first. The human can mark tasks done; an unchecked task is never silently treated as resolved. Do not mark the owner's task done without verified completion or their clear confirmation.

Kiwi owns reconciliation with actual assignments and handover status. Dashboard auto-refreshes recorded reports but does not stream internal thought or guarantee unattended continuous execution.

## Subteams (v1.7)
Each department head may request genuinely independent subordinate workers under docs/subteam-protocol.md. Register only a real launched worker with head ID, stable worker ID, name, scope, actual status and details through report_subagent_status; report to Kiwi if the tool is absent. Mark work completed/retired accurately, retain history. The map shows actual subteams; capacity to recruit is not active headcount.

## Department inbox and planned seats (v1.9.0)
Use the actual private HQ department inbox; see docs/inbox-protocol.md. The plan in agents/planned-seats.json is separate from recruited workers. Mailbox flags reflect open/acknowledged assignments, not ambient activity.
