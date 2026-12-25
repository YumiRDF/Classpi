# Ordered GERUI traffic-light module — identification and driver planning

**Version:** 0.3 · **Owner:** Hotaru · **Checked:** 2026-12-26

**Requirements:** SC-007 (physical ventilation LED), ENG-001 (hardware safety), HW-02 (physical LED acceptance).  
**Status:** The owner provided front, rear and angled views of the actual unpowered module. Terminal labels, component layout and mounting features are now identified. Circuit topology, safe branch currents and operation remain **unverified**. A separate driver stage is required for our provisional design. **Do not connect the lights directly to a Pi GPIO pin.**

## Exact product reference and research evidence

The owner-provided Amazon short link redirected to [Amazon.de — ASIN `B0F5PXL3RM`](https://www.amazon.de/dp/B0F5PXL3RM). Version 0.1 could establish only that catalog ID because the public product page presented a challenge; no challenge was solved. Subsequently the owner supplied product screenshots (`IMG_9242.jpg`, `IMG_9243.jpg`, `IMG_9244.png`). Kiwi visually reviewed the screenshots; Library-indexed screenshot descriptions corroborate the product identity, packaging and advertised voltage. These are seller/listing claims and example product images, not proof of the delivered board's circuit or a manufacturer's datasheet. The separate product metadata includes unrelated processor/socket/PCIe fields, so it is not reliable electronic specification evidence.

| Characteristic | Evidence and conclusion |
|---|---|
| Ordered product reference | Amazon Germany ASIN `B0F5PXL3RM`, GERUI-branded mini LED traffic-light module, 8 mm LEDs, pack of 8, advertised for Arduino projects. Catalog identifier, not verified MPN/SKU. |
| Advertised mechanical size | 56 × 21 × 11 mm. |
| Advertised operation | 3.3–5 V; listed working currents red **13 mA**, yellow **13 mA**, green **25 mA**. Listing does not establish which voltage/current conditions these ratings refer to or the delivered item’s exact circuit. |
| Actual module and header | Photographs show a black T-shaped PCB with two base mounting holes, three stacked LED domes (red/yellow/green), four header contacts. With red uppermost, LEDs facing the observer and pins pointing down, the labels read **G, Y, R, GND** from left to right. **G** is the green branch label, **not GND**. |
| LED topology and polarity (common cathode/anode; active high/low) | **Not electrically verified** — GND and individual colour labels suggest a common return, not proof of the branch circuit. Confirm polarity and resistor paths with matching schematic or disconnected inspection before approval. |
| Onboard current-limiting resistors or active circuitry | Three apparent resistor packages are visible near the three LEDs. Value, tolerance, series connections and current are not established by photographs; confirm before driver selection. |
| Direct connection to Pi 4 GPIO at 3.3 V | **NOT APPROVED** — individual colours draw up to an advertised 25 mA under unspecified test conditions; 3.3 V/Arduino compatibility is not evidence that a Pi GPIO can safely drive them. |
| Physical module / illumination | Physical module photographed; actual illumination, colour mapping, currents and fit **not tested**. |

## Pi electrical restrictions and provisional driver design

The [Raspberry Pi hardware documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) defines the Pi header's 3.3 V GPIO signals and model-specific electrical characteristics; never apply 5 V to a signal. The [Pi 4 Model B datasheet](https://pip-assets.raspberrypi.com/categories/545-raspberry-pi-4-model-b/documents/RP-008341-DS-1-raspberry-pi-4-datasheet.pdf) gives drive-strength and voltage specifications. A drive-strength setting is not a per-pin constant-current limiter or a recommended LED load. One advertised branch draws 25 mA and the three advertised values sum to 51 mA under unspecified seller test conditions. Software selecting one color cannot be our electrical protection. A lower module supply *might* reduce LED current, but current cannot be reliably extrapolated from these ambiguous ratings; direct drive of any channel is not approved.

**Provisional architecture (not a wiring map):**

```text
Pi 3.3 V GPIO (control only, negligible load) → 3 independent buffered controls
       → verified per-color current-limiting path and rated LED supply
       → traffic-light module (confirmed common terminal/polarity)
```

The driver, not a GPIO pin, will carry the LED current. Select the topology only after the actual common terminal and circuit are identified:

- **Common-anode passive module:** independent cathode branches can use individual low-side switches (3.3 V logic-level enhancement NMOS devices with on-resistance specified at the actual gate drive, or appropriately biased NPN drivers), and a verified shared positive LED supply. A MOSFET threshold specification alone does not establish adequate conduction. Include suitable gate/base limiting and default-off bias; do not allow load supply voltage into the Pi.
- **Common-cathode passive module:** with the shared cathode at common return, individual LEDs must be **sourced**, not independently switched by a single low-side return transistor. Use three suitable 3.3 V-controlled high-side channels (e.g. rated load switches or P-channel switches with a proper level-isolating control stage). In particular, do not connect a gate pulled up to a 5 V load supply directly to a Pi GPIO.
- **Powered/active module:** if the delivered board instead contains driver circuitry, verify its actual power/input ratings, input loading, truth table, and whether it can backfeed any GPIO. Select an appropriate buffer or level-safe interface only after that verification.

Each illuminated branch requires effective current limiting; do not count a zero-ohm jumper as a resistor. Once actual series resistance, LED forward voltage and supply are known, calculate the worst-case branch current against component ratings (including supply tolerance and switch drop) and resistor dissipation. Use independent default-off control, one intended color at a time, and safe-off behavior at startup and controlled shutdown. Supply, switching ratings, common return and fault margin must be reviewed together. If a separate rated low-voltage supply is used, choose common-reference/isolation appropriate to the verified driver; never route a 5 V load rail to a Pi signal. No GPIO numbers or module power pins are assigned until physical inspection and the safe driver plan are approved. Do not select or buy components merely from these listing claims.

## Remaining owner-only evidence — HW-LED-ID-001

The seller and *actual module photo* portions are complete. No further photos of this module are needed for the initial review. In the later supervised wiring window, verify its labelled common return, polarity and one resistor path per colour with a matching schematic or qualified, unpowered continuity/diode/resistance inspection. In-circuit resistance readings alone may be ambiguous. Only after a driver and per-branch limiting are reviewed, use a current-limited low-voltage test supply with the Pi disconnected to verify each colour, voltage, worst-case current and off-state. Record measurements; do not use a Pi GPIO pin to discover polarity or current. If a driver or meter is unavailable or the path remains unclear, keep LEDs disconnected and use mock mode. No purchase authorized.

For mechanical design, allow insulated clearance behind the exposed solder joints, tolerance around the three lenses, the actual right-angle plug and cable bend, two mounting holes and access for removal. A replaceable push-in carrier or fastener coupon can be drafted now; seller dimensions are nominal. The driver belongs in a separate serviceable electronics area, not the ambient sensor bay. [Supplied sensors and CAD handoff](supplied-sensors.md).

Hotaru will establish the correct common terminal, polarity, branch-current limiting, rated supply and switch type, then provide the reviewed actual pin map with Ritsu. If photos do not settle the board circuit, request a separate agreed unpowered inspection/measurement before connecting it. The owner performs all wiring with power disconnected. Mock LED progress remains independent. Actual red/yellow/green/off observation, command IDs, and automatic dashboard decision parity remain the HW-02 verification gate; successful software writes alone do not certify physical illumination. No wiring, GPIO access, component purchase or physical test was performed during this revision.
