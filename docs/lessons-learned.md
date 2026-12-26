# ClassPi engineering lessons — public educational summary

Recording failures and what they teach is part of engineering. These lessons summarize school-product development checks; exact review records are maintained with the relevant reviewed artifacts. A simulated test, a CAD model and a physical observation are not interchangeable.

| Lesson | What we learned from review | Next check |
|---|---|---|
| LL-001 · Component CAD | Independent geometry review found a hidden collision in an early component model. Correction improved provisional geometry. | Measure the real parts and verify actual fit separately. |
| LL-002 · Enclosure | Bare component models can clear each other while cable connectors collide. | Check the complete assembly, cables, airflow and service access; validate physical fit before final printing. |
| LL-003 · Connectivity | A device name and a functioning website are different things; loss of network observations must not be interpreted as continuing connectivity. | Verify local access on the intended network and that disruption produces an honest warning. |
| LL-004 · Storage | Deterministic synthetic history and an independent restore check show how to test persistence. A projection is not a measured year of operation. | Test longer-duration physical data and recovery before making long-term claims. |
| LL-007 · Usability | A translated interface can still be hard to read on a narrow phone screen. | Review readable charts, recommendations and warnings in both languages and on real devices. |
| LL-008 · Sample freshness | Reopening a software component does not necessarily mean a sensor creates a new measurement. | Verify fresh measurements and show clear missing or invalid values. |
| LL-009 · Time | Changes in a computer's clock can make old measurements look recent if not handled carefully. A broad passing test suite does not prove individual safety cases. | Independently validate time-related and missing-data behavior before acceptance. |
| LL-010 · Missing measurements | A historical valid reading is not evidence that the current reading is valid. | Show the current fault distinctly from earlier valid history and keep recommendations honest. |

Use these lessons when reviewing the next version. The [school requirements](requirements-matrix.md) state the actual acceptance gates. The [technical guide](technical-guide.md) explains the underlying ideas in student-friendly language.
