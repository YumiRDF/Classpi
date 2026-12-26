# ClassPi engineering responsibilities — public overview

The project combines a Raspberry Pi classroom monitor, sensors, local data analysis, a website and a printable enclosure. The students retain responsibility for understanding, assembling and demonstrating the product. This public overview explains how the project disciplines cooperate; implementation contracts and internal records are maintained separately.

| Role | Contribution and handoff | How the contribution is checked |
|---|---|---|
| [Kiwi](../agents/overseer.md) | Coordinates student requirements and the specialist contributions. | Check that the combined product addresses the school requirements and that outstanding work is identified. |
| [Hotaru](../agents/hardware.md) | Sensor and indicator selection, measurement interpretation and safe assembly guidance for the software and enclosure teams. | Compare each sensor's output with an appropriate independent check; distinguish actual physical indicator observations from simulations. |
| [Shigure](../agents/data-backend.md) | Collects measurements, preserves history, calculates statistics and produces the ventilation recommendation used by the website and indicator. | Check calculation examples, missing measurements, history persistence and recommendation behavior. |
| [Kohaku](../agents/dashboard.md) | Presents measurements, charts, recommendations and understandable warnings to students. | Check readability, accessibility, behavior with missing data, and phone and desktop presentation. |
| [Kazane](../agents/integrations.md) | Integrates outdoor weather and the school's MQTT requirement. | Verify correct interpretation and delivery of measurements; check that local monitoring still works without outside services. |
| [Ritsu](../agents/devops-qa.md) | Independent software, installation, recovery and product verification. | Reproduce documented tests, distinguish simulation from physical observation, and record unresolved results. |
| [Koyori](../agents/requirements-delivery.md) | Requirements, technical explanations and student demonstration preparation. | Ensure every school requirement has a measurable test and that both students can explain the product. |
| [Takumi](../agents/mechanical.md) | Designs the printable enclosure and component mounts with safe access and room-air exposure. | Review model geometry and clearances; actual measured fit and printing require human verification. |
| [Chihaya](../agents/subagents/ritsu/chihaya.md) | Additional browser testing. | Repeat relevant browser tests and report limitations. |
| [Fuyune](../agents/subagents/kohaku/fuyune.md) | Illustrative design support. | Review the artwork as illustrations, not as classroom test evidence. |
| [Suzune](../agents/subagents/kohaku/suzune.md) | Room illustration concept support. | Review the artwork as illustrations, not as classroom test evidence. |

## Shared quality rules

A contribution needs a clear purpose, a reproducible check and an honest description of what remains unknown. Review changes that affect another component with the responsible specialist. Physical tests are separate from computer simulations and digital models. A school-ready release requires actual product evidence, not merely a completed source file.

Read the [German team overview](team-rundown-de.md), [school requirements](requirements-matrix.md), [technical guide](technical-guide.md) and [lessons learned](lessons-learned.md).
