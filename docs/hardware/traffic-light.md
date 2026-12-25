# Ordered GERUI traffic-light module — identification and driver planning

**Version:** 0.2 · **Owner:** Hotaru · **Checked:** 2026-12-25  
**Requirements:** SC-007 (physical ventilation LED), ENG-001 (hardware safety), HW-02 (physical LED acceptance).  
**Status:** Ordered catalog product and advertised ratings identified from owner screenshots; delivered board circuit, terminal order and actual current remain **unverified**. A separate driver stage is required for our provisional design. **Do not connect the lights directly to a Pi GPIO pin.**

## Exact product reference and research evidence

The owner-provided Amazon short link redirected to [Amazon.de — ASIN `B0F5PXL3RM`](https://www.amazon.de/dp/B0F5PXL3RM). Version 0.1 could establish only that catalog ID because the public product page presented a challenge; no challenge was solved. Subsequently the owner supplied product screenshots (`IMG_9242.jpg`, `IMG_9243.jpg`, `IMG_9244.png`). Kiwi visually reviewed the screenshots; Library-indexed screenshot descriptions corroborate the product identity, packaging and advertised voltage. These are seller/listing claims and example product images, not proof of the delivered board's circuit or a manufacturer's datasheet. The separate product metadata includes unrelated processor/socket/PCIe fields, so it is not reliable electronic specification evidence.

| Characteristic | Evidence and conclusion |
|---|---|
| Ordered product reference | Amazon Germany ASIN `B0F5PXL3RM`, GERUI-branded mini LED traffic-light module, 8 mm LEDs, pack of 8, advertised for Arduino projects. Catalog identifier, not verified MPN/SKU. |
| Advertised mechanical size | 56 × 21 × 11 mm. |
| Advertised operation | 3.3–5 V; listed working currents red **13 mA**, yellow **13 mA**, green **25 mA**. Listing does not establish which voltage/current conditions these ratings refer to or the delivered item’s exact circuit. |
| Actual module variant and connector pin count/order/labels | **Unknown** — listing image shows a small PCB with colored LEDs and a header, but the delivered board labels and common terminal are not confirmed. |
| LED topology and polarity (common cathode/anode; active high/low) | **Unknown** — do not infer from generic modules or a claim that it plugs into Arduino pins. |
| Onboard current-limiting resistors or active circuitry | **Unknown** — markings, presence, series connections and resistance values need inspection/documentation. |
| Direct connection to Pi 4 GPIO at 3.3 V | **NOT APPROVED** — the listed green current alone exceeds the Pi individual GPIO limit; advertised 3.3 V supply/Arduino compatibility is not evidence that a GPIO can safely supply the LED current. |
| Physical module delivered/illumination verified | **NOT VERIFIED**; no physical action performed. |

## Pi electrical restrictions and provisional driver design

The [Raspberry Pi hardware documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) specifies 3.3 V GPIO signals, **not 5 V tolerant**, and lists maximum pin and total GPIO currents of 16 mA and 50 mA. The [Pi 4 Model B datasheet](https://pip-assets.raspberrypi.com/categories/545-raspberry-pi-4-model-b/documents/RP-008341-DS-1-raspberry-pi-4-datasheet.pdf) gives the drive-strength and voltage specifications. These are limits, not recommended operating loads. The advertised green channel is already over the individual limit; red/yellow are close to it, and if all three accidentally energize the seller values sum to 51 mA. Software selecting one color cannot be our electrical protection. A lower module supply *might* reduce LED current, but current cannot be reliably extrapolated from these ambiguous ratings; direct drive of any channel is not approved.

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

The product-title screenshot portion of the request is satisfied. When the part is available, please provide **one clear front and one clear back photo of an unpowered, disconnected module**, with connector labels, PCB markings, resistor codes and other components legible. Include any supplier wiring sheet if present. No need to resend the Amazon listing. If the owner already has MOSFET/transistor/driver boards and resistor assortments, identifying them may help us choose a safe driver once topology is known; do not purchase anything new based on the provisional plan.

Hotaru will establish the correct common terminal, polarity, branch-current limiting, rated supply and switch type, then provide the reviewed actual pin map with Ritsu. If photos do not settle the board circuit, request a separate agreed unpowered inspection/measurement before connecting it. The owner performs all wiring with power disconnected. Mock LED progress remains independent. Actual red/yellow/green/off observation, command IDs, and automatic dashboard decision parity remain the HW-02 verification gate; successful software writes alone do not certify physical illumination. No wiring, GPIO access, component purchase or physical test was performed during this revision.
