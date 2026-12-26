# Department subteam protocol — v1.8.1

The project owner authorized each actual specialist head to recruit and manage subordinate AI workers. Kiwi remains the sole overseer and communication channel.

## Authority and constraints
- Each head may delegate genuinely independent, bounded work in its department to a subagent when it improves quality or speed. The head remains accountable for technical decisions, testing, handover quality and integration.
- The runtime has a finite global concurrency limit. Coordinate slots with Kiwi; allocate or queue workers intentionally. Do not manufacture agents or parallelize a dependent task just to increase headcount. No unlimited/recursive fan-out; grandchildren require explicit Kiwi review and actual available capacity.
- Use the strongest supported model/reasoning effort as agreed with the owner, recording failed launch/availability accurately. Give each new worker a distinctive project name.
- For each worker create a versioned task instruction record `agents/subagents/<department>/<worker-id>.md`: display name, head, scope, owned files, expected output/evidence, allowed interfaces, constraints, handover receiver, model/effort requested, and status. Reissue it when behavior changes.
- A subordinate must follow the common AGENTS.md rules and relevant role/contract, never touch hardware or unrelated code, never expose secrets, never publish or deploy independently, and document their work. Head reviews and accepts or returns the exact artifact before passing it to Kiwi.
- A head may ask Kiwi for a cross-department reviewer. Subagents report to their assigned head and Kiwi. Under docs/project-channel-policy.md an owner may address a project inquiry to a named actual subagent; Kiwi coordinates routing with the parent and relays the genuine attributable response, or reports pending/unavailable. No worker contacts a human independently, accesses the other person’s chat, impersonates a colleague, or gains new scope because it receives a request. A teammate request naming a real worker requires Kiwi validation/assignment.
- Register a real launched subordinate in private Mission Control with its stable ID, parent head ID, display name, role, current task and real state. Update at each actual transition. When tools aren't available send the report to Kiwi. Do not register hypothetical proposed roles as actual running workers. Completed/retired workers remain visible as historical team members.
- Owner action pins are routed through the relevant head and Kiwi; only genuine owner-only requests belong on the board.

## Registration record
Department ID (hotaru, shigure, kohaku, kazane, ritsu, koyori, takumi), stable worker ID, name, role, assigned task, actual state, reported model/config if known, instruction file revision, last verified update and handover status. Kiwi reconciles the roster and global capacity.

Every actual subordinate reads applicable [lessons learned](lessons-learned.md), and reports real material good/bad/corrected outcomes and repeat/avoid rules with evidence through their lead. Record actual handoff and review; no fabricated lesson or test, no new task from a prior lesson alone. Koyori consolidates, Kiwi and affected receivers approve changes. Historical task scopes remain unchanged.

If an actually recruited subordinate attends all-hands, contribute genuine prepared substantive project topics as relevant, attributed via lead/Kiwi with evidence or precise uncertainty and requested decision/gate. Actual department leads including Kiwi prepare five distinct topics plus meaningful pending issues; the lead can integrate attributed subordinate evidence without fabricating or double-counting topics. Do not infer attendance, fabricate agenda topics or claim a missing response; record actual coverage honestly. Decisions and exact two-sentence meeting recaps to the owner remain Kiwi’s responsibility.
