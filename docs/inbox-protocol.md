# Department inbox and scheduling — v1.12.0

A mailbox is a real queue, not decoration. Each department head sees new assignments, returned handovers and dependency requests. Kiwi owns cross-team routing and a backup review schedule.

- On a new assignment/handover or wake, read applicable instructions, inspect the department's open inbox, acknowledge the specific item, prioritize blockers and safety, and choose the next actionable task.
- A head may delegate an independent piece to a real subordinate only after checking global capacity and scoped instructions. If nothing actionable remains, stay ready/waiting with the true reason; do not generate fake work or recruit for cosmetic headcount.
- Inbox states are `open` (new work due), `acknowledged` (lead owns/in progress), and `done` (accepted or deliberately closed by Kiwi/lead). Mailbox flag rises for pending open/acknowledged items and lowers when cleared. A pending owner hardware/decision request is on the separate owner board, not falsely marked as agent work.
- Leads send status and explicit handovers to Kiwi when the private HQ tools are unavailable. Kiwi posts actual task assignments and their acknowledgments using stable inbox IDs. Close only verified accepted work or documented cancellation/return; preserve history.
- Kiwi performs event-driven triage when results arrive and chairs actual all-hands at :15/:45 local time. Reconcile received status and handovers, open assignments, dependencies, blockers, affected-team reviews and next owners; route missing responses as pending or deferred. Workers are invoked for actual tasks, not presumed continuously running. Do not repeat active work; respect scope, budget/capacity and mandatory critical path; report only material progress or owner-required blockers.
- Team plans are kept separately from executed roster. A planned seat is empty until a real worker launches; never represent it as active.

- At separate :00/:30 department self-reviews, every actual lead targets two genuine independent own-area and cross-team reviews/hour when capacity permits; record actual completion, no material suggestion or deferred coverage. Submit suggestions through docs/suggestion-protocol.md rather than self-assigning unapproved scope or pinning speculative owner tasks. Kiwi decides and routes actual work; suggestions are separate from assigned inbox items.

## Proposed human project-channel request routing

Follow docs/project-channel-policy.md. Only verified scoped human project requests may enter the inbox. A teammate can view their own assignments, submit evidence for own tasks, message Kiwi and request a named actual worker; the request is not an automatic task or access grant. Kiwi validates scope/evidence/identity and records accept/return/queue without exposing the owner’s private tasks/chat. An owner inquiry to a named real lead/subagent stays a distinct inquiry (not a task until separately assigned); route through Kiwi and parent as relevant, report actual worker response or pending/unavailable, not fabricated activity. Use stable IDs and role-scoped evidence pointers. No personal ChatGPT or other human thread enters the project request/reply context.

Use [engineering contracts](engineering-contracts.md) to validate sender/receiver ownership at intake; route shared-interface changes to affected actual receivers for acknowledgment, version review and acceptance criteria at the half-hour audit before behavior changes.
