# ClassPi — how the classroom monitor works

ClassPi is a Raspberry Pi project for measuring classroom temperature, humidity and pressure, presenting useful measurement history, and giving a simple ventilation recommendation. This guide explains the components in everyday terms for both students. Simulated software tests and provisional models help during development; actual classroom measurements, physical indicator operation, safe assembly and final school acceptance must be established separately.

## 1. Computer and operating system

A Raspberry Pi is a small general-purpose computer. Its operating system, Raspberry Pi OS, manages the hardware, runs programs and provides networking. Python implements the application logic; the project uses a reproducible dependency environment so both students can install the software consistently. See the [installation guide in German](installation-de.md) and [README](../README.md) for the public project instructions.

## 2. Sensors and independent measurements

The AM2302/DHT22 measures temperature and relative humidity. The BME280 is intended to provide a second independent temperature and humidity measurement, plus atmospheric pressure. Boards with similar markings can contain a different chip; the actual part must be identified before claiming humidity measurement. Each sensor produces its own result, unit and time. A fault in one sensor must not make the other appear faulty. Relative humidity describes how saturated the air is at its temperature, rather than the absolute quantity of water.

GPIO (general-purpose input/output) and I²C (a shared digital communication bus) are ways for the Pi to exchange signals with suitable modules. Actual electrical compatibility, identification and safe wiring require physical inspection, appropriate guidance and human verification. Simulation supplies controllable example values to test the software without suggesting a real device has measured them.

## 3. Collection, history and statistics

The software periodically requests measurements and remembers each sensor's result. It records valid observations along with time, source and unit, and distinguishes missing or failed data instead of making up a number. The database, SQLite, stores the history locally in a file-based relational database. Historical records allow the web page to draw trends over different periods and report minimum, maximum, arithmetic mean and count. A chart can group measurements into time intervals to avoid drawing every individual sample, but the statistics should still reflect valid measured values.

For example, readings of 21.5 and 22.5 °C have a mean of (21.5 + 22.5) / 2 = 22.0 °C. If a third reading is missing, it must not be treated as zero. A missing section of chart is honest; interpolating it would falsely imply observed readings. The data must remain available when outside services are unavailable, and reliable backup and recovery are part of the finished system's verification.

## 4. Ventilation recommendation and indicator

The project compares eligible recent temperature and humidity readings with adjustable thresholds and creates one green/yellow/red recommendation. Green is an ordinary comfort indication, yellow asks for caution or consideration of ventilation, and red is a stronger recommendation to act. Hysteresis means the return to a lower warning level uses a slightly different threshold; it helps prevent rapid switching around a boundary. Missing, invalid or old measurements must not be presented as confidently healthy. A past valid value can help interpret history but does not establish a current valid reading.

The website and the physical traffic-light indicator should reflect the same recommendation. Software calculation and command testing do not prove which lamp actually illuminates: students must check the actual indicator. Temperature and humidity alone do not measure carbon dioxide or certify safe air quality.

## 5. Classroom website

A web browser displays data obtained from the application through a defined software interface. The browser does not need to control the sensors directly. The Overview helps interpret independent measurements and the recommendation; History displays charts and statistics; Settings explain adjustable ventilation limits. Labels, units, timestamps and clear messages about missing data help the viewer understand what is shown. Desktop and phone presentation should be tested separately on the finished product.

The actual classroom page is separate from illustrative development graphics. Its purpose is to report the classroom measurements accurately, not display project workers or decorative activity.

## 6. Outdoor weather, MQTT and local networking

Open-Meteo provides outside weather information for comparison with indoor conditions. Weather is an extra source: outages or unavailable weather must not stop indoor monitoring. An old weather observation should be identified as old rather than presented as current.

MQTT is a messaging protocol in which a publisher sends information to a broker under a topic, and subscribers receive matching messages. The school requires individual numerical measurement reporting. The teacher's confirmed topic and broker requirements must be used rather than guessed. Local monitoring must remain useful without the external messaging service.

A local network connects a phone or computer to the classroom monitor. A website is useful only when the intended devices can reach it, so the finished project needs actual school-network and phone access checks as well as a desktop test. Do not assume one network behaves like another.

## 7. Mechanical enclosure

The enclosure is a protective mechanical design, not just decoration. CAD models represent components, mounting points, connectors and clearance. Room-air sensors need exposure to room air, not heat trapped inside the computer case. Leave access for cables and maintenance; consider strain relief, safe assembly and suitable printing materials. A digital model may pass geometry checks but still not fit a real component. Human measurements, unpowered fit checks and safe physical tests are essential before treating the design as finished.

## 8. What independent testing contributes

Development checks include simulated independent sources and missing-data cases, statistics calculations, storage and recovery, ventilation decisions, website behavior and provisional geometry. Independent review can identify faults even when a broad test suite passes. Learn from returned cases and review corrected versions before claiming acceptance. No computer simulation or CAD result verifies a physical reading, a real illuminated indicator, measured fit or the final on-site demonstration.

See the [requirements matrix](requirements-matrix.md) for the measurable school gates, [engineering lessons](lessons-learned.md) for learning from review, and [public evidence overview](release-ledger.md) for the evidence boundaries.

## 9. Explain and demonstrate the system

Both students should be able to trace a single measurement from sensor to Raspberry Pi to stored history and browser, explain how the ventilation recommendation is calculated, and show how the system treats unavailable data. Explain the difference between simulation and physical measurements; report only checks actually performed. The [German team overview](team-rundown-de.md), [AI-use summary](ai-use-summary.md) and [two-person rehearsal](marketplace-rehearsal-de.md) help prepare this explanation.

### Teach-back questions

1. Why do the two sensors keep separate measurements rather than just one average?
2. How is a mean calculated and why are missing numbers excluded?
3. Why should an old or failed reading not produce an apparently healthy recommendation?
4. Why does a software command not prove the traffic light actually illuminated?
5. What happens to local monitoring if weather or MQTT is unavailable?
6. Why must a printed enclosure be checked against the real hardware?
