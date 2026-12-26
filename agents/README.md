# ClassPi engineering team

Each role is a versioned worker with one clear parent, owned area and reviewed handovers. The human project owner directs Kiwi; Kiwi integrates the work and coordinates the shared concurrency budget. Every department may recruit bounded actual subagents. The hierarchy below includes the actual established roles and recruited subagents; the authoritative roster is in [manifest.json](manifest.json).

```mermaid
flowchart TD
    Owner["Human project owner"] --> Kiwi["Kiwi · Overseer"]
    Kiwi --> Hotaru["Hotaru · Hardware"]
    Kiwi --> Shigure["Shigure · Backend"]
    Kiwi --> Kohaku["Kohaku · Dashboard UX"]
    Kiwi --> Kazane["Kazane · Integrations"]
    Kiwi --> Ritsu["Ritsu · DevOps QA"]
    Kiwi --> Koyori["Koyori · Requirements Delivery"]
    Kiwi --> Takumi["Takumi · Mechanical & 3D Design"]
    Ritsu --> Chihaya["Chihaya · Independent Browser QA"]
    Kohaku --> Fuyune["Fuyune · Character & Production Art"]
    Kohaku --> Suzune["Suzune · Room Art"]
```

| Stable ID | Display name | Role instructions |
|---|---|---|
| kiwi | Kiwi | [Overseer](overseer.md) |
| hotaru | Hotaru | [Hardware & sensors](hardware.md) |
| shigure | Shigure | [Data & backend](data-backend.md) |
| kohaku | Kohaku | [Dashboard & UX](dashboard.md) |
| kazane | Kazane | [Integrations](integrations.md) |
| ritsu | Ritsu | [DevOps & QA](devops-qa.md) |
| koyori | Koyori | [Requirements & delivery](requirements-delivery.md) |
| takumi | Takumi | [Mechanical & 3D Design](mechanical.md) · v1.2.0 |
| ritsu-chihaya | Chihaya | [Independent browser QA](subagents/ritsu/chihaya.md) · Ritsu department |
| fuyune | Fuyune | [Character & production asset artist](subagents/kohaku/fuyune.md) · v1.2.0 · Kohaku department |
| suzune | Suzune | [Room concept artist](subagents/kohaku/suzune.md) · v1.1.0 · Kohaku department |

See [Worker versioning](../docs/worker-versioning.md), [Team change history](../docs/team-changelog.md), [Subteam protocol](../docs/subteam-protocol.md), and [Handover protocol](../docs/handover.md). Live status and owner tasks are recorded in the private mission-control dashboard, separately from this public structure.

Future staffing plans are in [planned-seats.json](planned-seats.json). These are not active workers. See [inbox protocol](../docs/inbox-protocol.md) for assignment and handover routing.

Independent review proposals follow [suggestion protocol](../docs/suggestion-protocol.md). Proposed common baseline v1.13.0 revises the overseer and six original lead role versions to v1.12.0. Takumi is a genuinely recruited seventh specialist lead, instruction v1.2.0, with no recruited assistants. Tobari, Sazanka and Kohane are reserved future seats only. The 11 registered workers are Kiwi, seven department leads and three existing subordinate workers, not concurrent activity. Own-area and cross-team self-reviews target :00/:30 per lead; separate Kiwi-chaired all-hands :15/:45, subject to actual capacity. Actual assistants retain scoped instructions and report suggestions through their parent. [Release checkpoints](../docs/release-checkpoints.md) separate Kiwi-reviewed development candidates from explicitly owner-approved checkpoints.

Proposed [private project-channel policy](../docs/project-channel-policy.md) defines isolated project-only human threads and Kiwi-mediated real-worker inquiries/requests. This organizational draft is not proof of implementation, deployed website chat or any teammate invitation/access. Actual roster membership and parent links are unchanged. Fuyune’s approved Takumi production-art remit is revised separately to v1.2.0; other subordinate task-specific scopes remain unchanged.

Read the [living engineering contracts index](../docs/engineering-contracts.md) and canonical role/interface files before assignments; each half-hour audit checks actual change and receiver acknowledgment, not speculative activity.

Read relevant durable [engineering lessons](../docs/lessons-learned.md) before assignments and report material actual good/bad outcomes through handovers and half-hour review. Apply versioned approved rules, not invented activity or unverified physical conclusions.
