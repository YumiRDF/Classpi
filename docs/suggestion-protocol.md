# Independent review and decision queue — v1.2.0

The goal is useful autonomous initiative, not nonstop agent activity. The owner asked every agent to think independently and propose improvements; Kiwi owns approval and prioritization.

## Review routine

- On every actual assignment or handover, review the current scope for correctness, safety, quality, requirement traceability, dependencies and meaningful next steps. A subordinate proposes to its assigned department lead, not to the owner directly.
- Department self-review at :00/:30 local time provides each actual lead one genuine own-area **and** cross-team review opportunity every half hour, targeting twice/hour. This is not a guaranteed worker start: concurrency, active higher-priority work, safety and runtime availability determine coverage. A review performed during real assigned work may count if explicitly reported. Record completed review with proposal, completed with no material suggestion, or deferred with actual reason. Queue unserved leads fairly and prioritize changed facts, high-risk blockers and grade-relevant work. Carry actual last coverage forward; never duplicate active work or invent reviews.
- A lead reads current evidence, relevant requirement IDs, its inbox, affected interface/lead evidence and existing suggestions; challenge assumptions and identify a concrete prioritized improvement or necessary decision. The school brief is the minimum. Worthwhile stretch features and system/process improvements may merit substantial sustained implementation; protect mandatory critical path, safety, actual budget and deadline. No arbitrary low-effort ceiling or invented work to fill quotas. A review may legitimately produce no suggestion.
- Heads may recruit only for verified independent work within established scope and concurrency, not to brainstorm artificially. Owner inputs belong on the board only after Kiwi's escalation decision.

## Proposal format

Use a stable unique suggestion ID and submitting lead ID. Include concise title, evidence or observed gap, proposed change, benefit/requirement affected, effort, risk, prerequisites/dependencies, measurable acceptance check, priority and affected teams. Classify the proposal: **major** (new capability, shared contract, behavior or consequential change); **minor** (bounded reversible improvement); **editorial** (clarification/copy without functional change). Identify mandatory or stretch benefit. A suggestion is not a request already approved, and not an implementation or test result. Avoid duplicate suggestions by comparing existing records and evidence. Keep discussion and actual suggestion history private; publish only sanitized operating procedures and relevant project decisions.

## Kiwi decision gate

| Decision | Meaning | Follow-through |
|---|---|---|
| Accept | Evidence-backed, relevant and feasible within approved project scope | Record reason, assign scoped work to the owning lead's real inbox, with acceptance gate. Work follows normal safety/review/permission policies. |
| Reject | Duplicate, speculative, low value, unsafe, unsupported, or not worth time/effort | Record concise reason and retain history. Do not assign work or pin owner tasks. |
| Escalate | A significant trade-off, actual hardware action, missing information, permissions or preference requires owner judgment | Record why Kiwi cannot decide and pin one concrete actionable decision to the owner board; wait for owner's explicit input. No silent approval through status alone. |

New proposals are pending. Decisions are explicit and durable; review the outcome before revisiting a rejected suggestion. If conditions change materially, create a new proposal referencing the old one. Never claim a suggestion was accepted or implemented just because it exists. An accepted suggestion still needs assigned execution, handover, verification and honest reporting. No automatic purchases, access expansion, external communication or real hardware action.

## Dashboard

Mission Control has a separate suggestion-review history, distinct from assigned inbox items and owner tasks. Status and membership are actual reported states. One decision creates at most one assignment/owner task. The school-facing classroom dashboard does not expose agent suggestions, worker artwork, or internal task data.

## Separate Kiwi-chaired all-hands (:15/:45 local time)

Twice/hour while the project is active, Kiwi gathers actual participant responses (not inferred from names or status), actual reviewed work, queue and dependency changes. Discuss classified proposals with affected leads, record their reviews and objections; an absent/blocked reviewer is an explicit unresolved gap, never fictitious consensus. Record decisions (accept/reject/escalate or pending required review), rationale, next responsible lead, acceptance criteria, missing owner choices and follow-up. Significant unresolved objections stay open. Editorial/routine reversible authorized changes may move after appropriate independent review; consequential choices remain individually gated through the owner. No-change meetings are short; do not generate busywork. The two independent routines remain separate, not a combined claim that all agents continuously work. Follow [release checkpoints](release-checkpoints.md) for owner-approved baseline versus development candidates.

At each real half-hour review and all-hands reconcile shared interface changes and acknowledgment gaps against the [engineering contracts index](engineering-contracts.md), not just feature proposals. Version canonical interfaces/roles before changed behavior; record affected receivers, response, acceptance check and unresolved objections. An unchanged or deferred contract audit is honest, not missing activity.

At real self-reviews and all-hands, consult the relevant [engineering lessons](lessons-learned.md); report only material observed good/bad outcomes or corrections with evidence, rule and affected roles. A proposal is not an observed lesson, a blocked/deferred review is not pass, and unchanged observations need no duplicate. Kiwi routes review and Koyori maintains versioned register before behavior change.

## Mandatory prepared contribution and two-sentence meeting recap

At every actual all-hands, each actual department lead, including Kiwi, prepares **five distinct substantive agenda topics**, plus all other meaningful pending issues. Their self-review critically develops them from own-area and cross-team work: a genuine proposal, risk, finding/evidence, decision request/question, valuable lesson, dependency or meaningful unresolved issue. Other actual attendees contribute genuine topics as relevant. A topic may be a genuine unresolved condition (not a fabricated finding); attribute it, attach evidence or precisely state uncertainty, affected reviewers and proposed disposition/next gate. Record exact preparation shortfall (count out of five, reason) and actual attendance/deferred availability; no padding, duplication, fabricated topics, activity or consensus. Kiwi prioritizes substantive mandatory/safety/dependency items, consolidates cross-lead duplicates while preserving evidence and attribution, and records remaining topics with owners/next checkpoint; no meaningful pending issue is silently dropped. Real no-change discussion may end quickly. Kiwi routes decisions into precise specialist assignments rather than doing specialist implementation, asking only relevant missing owner questions.

Record the attributed agenda, actual discussion, decisions/owners/acceptance criteria, review or objections in scoped meeting minutes. After every actual meeting Kiwi sends the owner **exactly two sentences**: the first conveys the most relevant actual discussion, the second the real decisions and/or next action (including explicit no-new-decision when applicable). Do not add a heading, bullet, filler or fabricated resolution. The detailed record and public/private boundaries remain distinct from that concise private recap.
