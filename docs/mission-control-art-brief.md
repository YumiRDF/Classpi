# Mission Control — graphics quality brief

**Revision 2.1 · 25 December 2026 · Responsible lead: Kohaku · Approval: pending owner review**

This supersedes the first concept-round visual direction. The owner rejected the earlier character studies as lacking personality and detail, and the room illustrations as not genuinely two-dimensional top-down. This is a task-level art acceptance brief, not a change to the project’s worker authority or an implementation approval.

## Product boundary — development only

Mission Control is the private engineering team's development dashboard. Its sprites, themed rooms, inboxes, owner task board and idle animations must never become part of the school-facing ClassPi product, partner Pi installation, or its measured-data interface. ClassPi has its own separate, practical interface for sensor values, history, analytics, ventilation and settings. Design or implementation changes in one interface do not imply changes in the other.

## Character design

- Original, high-detail anime-influenced pixel art, with deliberately drawn crisp pixel clusters and a consistent palette. No blurred or smooth-vector look, or generic block figures.
- Use approximately 96×144 to 112×160 native pixels per full-body study, scalable at integer multiples using nearest-neighbor filtering.
- Less chibi: believable stylized proportions, distinct hair and faces, individually shaped silhouettes, deliberate outfit construction, role-specific accessories, varied highlights and shadows.
- Kiwi is female. Distinct themed outfits and body language should express each person's actual department without changing their role or inventing status.
- Show five clearly distinct representative characters per style sheet in a coherent visual direction. Use the same representative roles across comparative sheets. The eventual approved implementation must cover the full actual roster, with future seats for legitimate new workers.
- Frame sprites consistently, with front or game-compatible three-quarter facing. Plan for directional walking and idle animations as production assets later.

## Room and map design

- **Strict orthographic 2D overhead, bird's-eye spatial layout.** Use a consistent room/corridor tile grid; tables, chairs, workstations, rugs, plants, mailboxes and doors must read as objects viewed from above. No isometric/oblique perspective, vanishing points, or front-facing room illustration.
- Use connected rooms and traversable shared corridors within one coherent headquarters map, with intelligible doors and collision boundaries. Distinct departmental décor should identify the team while preserving one consistent architectural language.
- Give every team lead an office and space for future team members. Include usable desks/seats, a mailbox/inbox indicator, appropriate equipment, shelves and distinctive decorative elements. Do not block entrances or pathfinding.
- Show five matching room studies per style sheet and, when feasible, a connected map preview that demonstrates shared walls/entrances/corridors. Each room should use the same style, scale and orientation as its peers.
- A mailbox represents actual pending work, not simulated telemetry. Idle sprite movement and leisure activities may be decorative, but visual state must not invent real agent activity.

## Review and handover

1. Produce **one** revised proof set: five character examples and five matching overhead rooms. Provide high-resolution PNG sheets and native source; verify at native scale and enlarged integer scale.
2. Kohaku reviews against these acceptance checks: five genuinely distinctive silhouettes and expressions; visible clothing and shading detail; consistent crisp pixels; strict overhead room geometry; recognizably themed rooms; readable shared grid, entrances, seats and mailboxes. Return any failing art to its artist for correction.
3. Present the proof to the owner before expanding further. After the owner accepts the quality direction, make ten distinct style sets, each with a matching five-character and five-room sheet. Do not implement the live graphics until the owner selects their final style(s).
4. Keep rejected concepts and private art workspace separate from accepted implementation. Record owner decisions, versioned briefs, review results and asset provenance. A concept draft is not final visual acceptance.

**Current scope:** review-only art. No live dashboard changes are authorized by this brief, and no new workers are created solely for visual display.
