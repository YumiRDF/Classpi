# ClassPi handover and review principles

A handover means that another contributor can understand, use and check a completed piece of work. It does not mean that every test has passed.

For each contribution, describe its purpose, the affected school requirement, the artifact or version being reviewed, how it was checked, the observed result, known limitations and the remaining work. An independent reviewer should accept the verified scope or explain what must change. Record which observations are simulated and which concern actual physical parts.

## How the main components fit together

- Hardware supplies independent sensor measurements and a physical indicator; software interprets the measurements and creates one ventilation recommendation.
- The website presents measurement history, statistics and the recommendation; external integration supplies weather and school-required measurement reporting.
- Enclosure design considers the dimensions of components, cables and exposure to room air. Digital geometry does not establish physical fit or safe assembly.
- Independent testing checks behavior and records missing evidence. Requirements and delivery turn the checks into a clear school demonstration plan.

The [engineering responsibilities](engineering-contracts.md) identify who contributes to each area. See the [requirements matrix](requirements-matrix.md) and [engineering lessons](lessons-learned.md) for what must be verified. Detailed implementation records are maintained separately.
