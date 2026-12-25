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
    Ritsu --> Chihaya["Chihaya · Independent Browser QA"]
    Kohaku --> Fuyune["Fuyune · Character Art"]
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
| ritsu-chihaya | Chihaya | [Independent browser QA](subagents/ritsu/chihaya.md) · Ritsu department |
| fuyune | Fuyune | [Character concept artist](subagents/kohaku/fuyune.md) · v1.1.0 · Kohaku department |
| suzune | Suzune | [Room concept artist](subagents/kohaku/suzune.md) · v1.1.0 · Kohaku department |

See [Worker versioning](../docs/worker-versioning.md), [Team change history](../docs/team-changelog.md), [Subteam protocol](../docs/subteam-protocol.md), and [Handover protocol](../docs/handover.md). Live status and owner tasks are recorded in the private mission-control dashboard, separately from this public structure.

Future staffing plans are in [planned-seats.json](planned-seats.json). These are not active workers. See [inbox protocol](../docs/inbox-protocol.md) for assignment and handover routing.

Independent review proposals follow [suggestion protocol](../docs/suggestion-protocol.md). The common baseline is v1.10.0; the overseer and six lead role versions are v1.9.0. Actual assistants retain their existing scoped instructions and report suggestions through their parent.
