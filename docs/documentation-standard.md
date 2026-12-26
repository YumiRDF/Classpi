# Documentation standard — v1.7.0

The project owner requested complete documentation of AI use and every technical component. Documentation is an acceptance deliverable for each specialist, not an optional polish task.

## AI use log
Koyori maintains dated files under docs/ai-log/ containing the relevant actual user requests, AI responses/decisions, human input, design choices, changes and observed outcomes. Include short attributable excerpts or accurate summaries of project conversations, explicitly mark redacted credentials/private details, and distinguish proposed from verified. Exclude unrelated account/payment conversations, passwords/tokens/private keys and hidden instructions/private reasoning. Record AI assistance transparently: what the human wanted, what AI did or suggested, what the human decided/did physically, what was tested, and unresolved limitations. Preserve prior entries and add corrections, do not rewrite history to look better.

## Component technical explanation
Each technical lead maintains a Markdown document under docs/components/ for their area. Required sections:
- Purpose and requirement IDs; why this component exists.
- Architecture and files/classes/functions; entry points and dependencies.
- Inputs/outputs with units, data schemas, interfaces and command examples.
- Step-by-step operation (what the code actually does), algorithm/decision logic and relevant trade-offs.
- Fault behavior, recovery, security/privacy and limitations.
- How to run and independently verify; actual observed test evidence and untested hardware checks.
- How to modify or extend, configuration keys and cross-team handovers.
- Reproducible, accurate explanation appropriate for both students to present in their own words; diagrams when useful.

Koyori owns the integrated technical guide and checks documentation at every handover. Ritsu tests the README and claims; Kiwi rejects implementation handovers lacking required component explanation. Do not document unavailable hardware as implemented.

## Project-channel isolation

Use docs/project-channel-policy.md. Keep dated private project decision records separate from shareable project facts, implementation docs and distinct website threads. Never import personal ChatGPT, private owner conversation or personal information into a teammate response or project knowledge source. Log only relevant redacted request/actual disposition and evidence necessary for project traceability; private chat bodies are not public or automatically shared. For routed actual-worker responses preserve verified source, actual status and redacted relevant content; never invent a reply.

## Durable, public-safe team learning

Every worker applies relevant [engineering lessons](lessons-learned.md) before assignment/handover and reports actual material successes, failures, corrections and evidence limitations to their lead/Kiwi/Koyori at actual handoffs and half-hour review. Koyori maintains stable IDs/dates/owners, context, outcome exact evidence and mode, why or uncertainty, repeat/avoid/next rule, affected roles, state and review checkpoint. Do not invent a learning event for an unchanged check; preserve previous negative evidence and superseding corrections. Keep raw private identities/chat/credentials/links outside the public register. Kiwi and affected receivers review rule/behavior changes, separate owner-approved release from candidate review.
