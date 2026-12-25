# ClassPi — single-build hardware inventory and procurement checklist

**Inventory v1.0.3 · 26 December 2026 · Hotaru → Kiwi/Ritsu/Takumi/Koyori · Review candidate, no purchase approval**

This living BOM covers the currently confirmed Raspberry Pi and one intended classroom build. The school assignment names six supplied categories: Pi 4, USB-C supply, DHT22, BME280, jumper wires, LED traffic light. A school listing is not a stock count; a product ordered is not proof of receipt; photographed packaging or a data sheet is not proof of electrical function. Keep owner and partner inventories separate. **Teampartner 3D-Druck** handles physical printing once measured dimensions, slicer and independent QA gates are met; the owner handles physical wiring only after electrical approval. This allocation does not establish a printer/stock, authorize a print, or certify hardware. See [requirements matrix](../requirements-matrix.md), [machine-readable BOM](inventory.json) and the evidence below.

## What we have vs what is still needed

| ID | Component | Scope | School listed | Confirmed or reported on-hand lower bound | Order evidence | Plan per build | Procurement |
|---|---|---|---|---:|---|---|---|
| HW-PI4 | Raspberry Pi 4 Model B Rev 1.5, 2 GB (b03115) | School baseline | Listed | ≥1 | — | 1 board | On hand — no buy |
| HW-PSU | Pi 4 USB-C power supply | School baseline | Listed | ≥1 (owner-reported) | — | 1 supply | On hand — no buy |
| HW-BOOT | Boot/storage medium (microSD or supported alternative) | Baseline support | — | ≥1 | — | 1 boot medium | On hand — no buy |
| HW-AM2302 | ASAIR AM2302 / DHT22 bare four-pin sensor | School baseline | Listed | ≥1 | — | 1 sensor | On hand — no buy |
| HW-BOSCH-280 | GYBMEP breakout labelled BME/BMP280 | School baseline | Listed | ≥1 | — | 1 board | Replace only if failed/wrong |
| HW-TRAFFIC | GERUI T-shaped 8 mm three-colour LED module | School baseline | Listed | ≥1 | 8/pack; totals ? | 1 module | On hand — no buy |
| HW-ENS-AHT | ARCELI ENS160+AHT21 combined breakout | Stretch/optional | — | ? | 2/pack; totals ? | 1 board | Await delivery confirmation |
| HW-JUMPERS | Insulated jumper wires / mating connectors | School baseline | Listed | ≥1 (owner-reported) | — | TBD wire/connector | Top up only if short |
| HW-DHT-PULLUP | AM2302 data pull-up resistor / reviewed harness | Baseline support | — | ? | — | 1 pull-up path | Required if absent |
| HW-LED-DRIVER | External 3-channel LED driver and per-branch limiting | Baseline support | — | ? | — | 1 3-channel assembly | Design, then confirm stock |
| HW-MOUNT-HARNESS | Breadboard / insulated interconnect mounting as appropriate | Baseline support | — | ? | — | TBD mounting assembly | Bench junction if absent |
| HW-COOLING | Installed cooler / heatsink / fan (if any) | Baseline support | — | ? | — | TBD cooling assembly | Check existing stock |
| HW-MECHANICAL | 3D-printed enclosure, fasteners, standoffs, vented ambient bay | Stretch/optional | — | ? | — | 1 enclosure set | Design, then confirm stock |
| HW-VERIFY-TOOLS | Suitable verification access: multimeter, current-limited test supply, reference ambient meter | Baseline support | — | ? | — | TBD test access | Meter/supply access — no buy |
| HW-RECOVERY-MEDIA | Compatible spare storage / card reader / backup destination | Stretch/optional | — | ? | — | TBD recovery access | Confirm access; borrow if possible |

`?` = unknown (not zero); ≥1 = at least one confirmed or explicitly reported as indicated, not exact stock count. “8/pack” and “2/pack” are listing contents only, neither ordered pack quantity nor receipt count. Meter/lab supply **access** does not establish ownership. CAD reference proxies/fit gauges and the accepted enclosure concept are not electronics replacements or physical-fit/print release.

## Procurement and owner board — practical next steps

The owner can order missing basic parts personally; no agent purchase and no new order/receipt is confirmed. No new Pi, PSU, boot card, AM2302, traffic light, meter or lab supply required now. Original USB-C PSU and a couple of jumpers are owner-reported on hand; PSU rating and exact jumper genders/count/length unknown. The running Pi has installed ~32 GB nominal MMC and 21 GiB available at inspection. Available meter/current-limited lab supply confirmed; reserve access for reviewed measurements, not purchase. The only remaining module photo is optional ENS160+AHT21 when available. Do not duplicate the stock-check, Takumi fit-measurement or Teampartner 3D-Druck prep tasks.

### Order-ready small sensor bench set (only if equivalent stock is missing)

This is the smallest sensible temporary procurement allowance, not a wiring release or final cable-size list. Use matching existing wires first. No additional generic component assortment, speculative LED-driver board or extra sensor purchase required. The exact final installed harness is still dependent on measured route and reviewed wiring.

| Qty | Specification | Why |
|---:|---|---|
| 1 (+1 optional spare) | 5.1 kΩ axial through-hole resistor, 0.25 W, ±5% or better | AM2302 data pull-up to the approved 3.3 V rail. Only when correct pull-up is absent; never add a duplicate blindly. |
| 1 | Modest solderless breadboard, e.g. 400 contact points, or existing reviewed equivalent | Temporary protected resistor/junction layout; no production enclosure claim. |
| 10 | Insulated 2.54 mm female–female jumper leads, 20 cm bench length | Four BME links, up to three AM2302 links in a reviewed direct/intermediate harness, modest spares. |
| 10 | Insulated 2.54 mm female–male leads, 20 cm bench length | Male device headers to temporary breadboard junctions; use existing matching leads. |
| 5 | Insulated male–male breadboard jumpers about 10 cm, **only if missing** | Short interconnects within the temporary junction. |

Lengths are conservative bench planning values: confirm mating fit and safe routing, do not claim installed dimensions or approved pin assignments. Manufacturer's AM2302 3.3 V link limit is 1 m; keep leads much shorter, including the I²C wiring. Don't add further I²C pull-up resistors until actual rail/resistance verified. See [ASAIR manual](https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf) and [sensor gates](supplied-sensors.md).

### Conditional, **wait** for electrical/mechanical review

- **External LED driver** (required by the conservative design): one suitable 3-channel assembly or three rated channels; 3.3 V-controlled, reset/high-Z defaults off, verified load supply, no possible 5 V backfeed. Plan ≥50 mA continuous switch capability per channel as margin on seller's maximum 25 mA claim, not a permissible LED current. Measure actual paths/ratings, provide per-branch limiting and supply margin for simultaneous fault state. G/Y/R/GND labels suggest common cathode, so independently **source** each channel if confirmed; a common low-side sink-only array cannot do that. If common anode is proven instead, use appropriate independent sinks. No assumption of onboard limiting, no exact driver part or resistor purchase yet, no direct GPIO. [Driver gate](traffic-light.md).
- **BME replacement** only if safe chip ID read does not establish a functional actual BME280 (0x60). The existing photo does not prove humidity. Ask for the exact documented compatible replacement only when failure/mismatch established.
- **Final cables/connectors and fasteners:** select lengths/genders/quantities after approved pin map, installed route/plug/bend and measured fit; v0.1.1 enclosure independently accepted as concept only. No print or mount-release based on guessed dimensions.
- **Optional stretch scope:** existing ordered ENS/AHT board remains unconfirmed delivery; verify one actual board, not substitute for BME/DHT. Cooling/material/backup media/reference device only if actual need; no speculative order.

### Timing: order-by without an invented shipment date

School marketplace: **29 Jan 2027**; internal gates: initial hardware evidence/blocked gate **4 Jan**, baseline MVP **11 Jan**, freeze **26 Jan**. For bench essentials missing from stock, order now with seller-confirmed receipt **by 2 Jan** (internal target leaving two days before initial evidence), or borrow from lab before that gate; no actual ETA is known. Prioritize a qualified reviewed LED/Bosch inspection at the earliest available window, then order any specifically approved driver/replacement with seller-confirmed receipt **by 8 Jan** (internal target leaving three days to the baseline MVP). Exact order-by = target receipt date minus actual seller-stated lead time, including holidays/handling; no supplier lead times checked or promised. If the receipt target is unavailable, borrow suitable verified parts or flag the schedule risk, advance mock work, and do not shortcut mandatory safety gates. No speculative rush purchase.

## Component ledger and acceptance gates

### HW-PI4 — Raspberry Pi 4 Model B Rev 1.5, 2 GB (b03115)

**School baseline** · SC-001, SC-002, SC-004, SC-007, SC-010 · School-supplied category: yes · Actual count: ≥ 1 · No additional order reported · On hand — no buy.

- **Evidence:** School brief; actual device model/memory/revision confirmed by Kazane's read-only SSH inspection on 26 Dec (relayed/verified by Kiwi); mock software installed and LAN served.
- **Function / interface:** Runs all sensing, local database, ventilation logic, web dashboard and MQTT/weather integrations. Standard 40-pin GPIO, I²C; Wi-Fi/Ethernet; USB-C regulated power; boot storage.
- **Compatibility and acceptance:** Actual Pi identified; no physical sensor or enclosure fit certified. Validate PSU, cooling, headless boot and physical harness.
- **Owner / next action:** No repeat Pi photo or model request; check actual cooler/connector envelope in fit window. **CAD:** TAK-ENC-001 v0.1.0 returned; v0.1.1 independently accepted concept-only; intended repo location `mechanical/enclosure/v0.1.1` (merge not yet verified); actual mounting, cooler and cable envelope pending.
- **References:** [www.raspberrypi.com](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/specifications/) · [www.raspberrypi.com](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) · [datasheets.raspberrypi.com](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) · [2026-12-25-pi-mock-install.md](../evidence/2026-12-25-pi-mock-install.md) · [2026-12-26-local-dashboard.md](../evidence/2026-12-26-local-dashboard.md)

### HW-PSU — Pi 4 USB-C power supply

**School baseline** · SC-002, ENG-001 · School-supplied category: yes · Actual count: ≥ 1 (owner-reported) · No additional order reported · On hand — no buy.

- **Evidence:** Owner reported (26 Dec) the original USB-C PSU supplied with the Raspberry Pi is on hand; actual nameplate/output rating and cable not independently read.
- **Function / interface:** Stable power for Pi and reviewed peripheral budget. Official 15 W USB-C example 5.1 V DC / 3 A; regulated supply appropriate to Pi 4.
- **Compatibility and acceptance:** Use existing original supply for the reviewed build if rating and peripheral headroom are adequate. Check nameplate in the normal electrical acceptance window; no repeat stock question or new PSU order. GPIO is not 5 V tolerant.
- **Owner / next action:** Retain original supplied PSU; nameplate verification remains an electrical sign-off detail, not a new order.
- **References:** [www.raspberrypi.com](https://www.raspberrypi.com/products/type-c-power-supply/) · [www.raspberrypi.com](https://www.raspberrypi.com/documentation/computers/getting-started.html) · [requirements-matrix.md](../requirements-matrix.md)

### HW-BOOT — Boot/storage medium (microSD or supported alternative)

**Baseline support** · SC-002, SC-004, SC-012, ENG-002 · School-supplied category: not listed · Actual count: ≥ 1 · No additional order reported · On hand — no buy.

- **Evidence:** Kazane read-only SSH check (26 Dec 2026) confirmed boot firmware and OS root on one MMC card device, 29.1 GiB total (~32 GB nominal), 21 GiB available at check, 512 MiB FAT boot and ext4 root. Exact physical brand/form factor and media health unverified; no serial recorded.
- **Function / interface:** Persistent OS and SQLite history. Installed MMC card (Linux block-device evidence); existing FAT boot and ext4 root. Exact physical form factor not established.
- **Compatibility and acceptance:** Capacity and installed boot medium confirmed read-only. Do not reimage or remove existing boot media. Confirm backups, storage health and headless recovery separately.
- **Owner / next action:** No repeat capacity/stock check or purchase needed for current running Pi. Partner install needs its own confirmed compatible boot medium.
- **References:** [www.raspberrypi.com](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/specifications/) · [www.raspberrypi.com](https://www.raspberrypi.com/documentation/computers/getting-started.html) · [installation-de.md](../installation-de.md) · [2026-12-25-pi-mock-install.md](../evidence/2026-12-25-pi-mock-install.md)

### HW-AM2302 — ASAIR AM2302 / DHT22 bare four-pin sensor

**School baseline** · SC-001, SC-009, ENG-001 · School-supplied category: yes · Actual count: ≥ 1 · No additional order reported · On hand — no buy.

- **Evidence:** School brief; owner front/back/side photos identify ASAIR AM2302 and four bare leads.
- **Function / interface:** Independent calibrated digital room temperature and relative humidity. Proprietary one-wire data; proposed 3.3 V power and data pull-up, not I²C/1-Wire probe interface.
- **Compatibility and acceptance:** Verify pin orientation, actual pull-up and short harness; independent fresh readings and checksum; no physical result yet.
- **Owner / next action:** Only pending fit dimensions and approved unpowered wiring/physical tests; no repeat photos. **CAD:** TAK-MECH-001 v0.1.1; intended repo location `mechanical/components/v0.1.1` (merge not yet verified); `exports/am2302-reference.stl`, `exports/am2302-fit-coupon.stl`; proxy/gauge independently reviewed in cloud; physical fit and repository merge pending.
- **References:** [www.aosong.com](https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf) · [supplied-sensors.md](supplied-sensors.md)

### HW-BOSCH-280 — GYBMEP breakout labelled BME/BMP280

**School baseline** · SC-001, SC-009, ENG-001 · School-supplied category: yes · Actual count: ≥ 1 · No additional order reported · Replace only if failed/wrong.

- **Evidence:** Owner actual purple PCB photos show VIN/GND/SCL/SDA and single mounting hole. Actual fitted chip unverified.
- **Function / interface:** Intended BME280 independent temperature/RH and absolute pressure; BMP280 cannot supply humidity. Breakout I²C 0x76 or 0x77 only after confirmed address; 3.3 V-facing host and verified breakout VIN/pull-ups.
- **Compatibility and acceptance:** Verify power/logic then target register 0xD0: require 0x60; BMP280 0x58 (or 0x56/57 sample) is not accepted. No assumed RH; no energized test yet.
- **Owner / next action:** No new purchase or repeat photo unless verified chip is wrong or broken; physical ID test after approved electrical plan. **CAD:** TAK-MECH-001 v0.1.1; intended repo location `mechanical/components/v0.1.1` (merge not yet verified); `exports/bme-bmp280-reference.stl`, `exports/bme-bmp280-fit-coupon.stl`; proxy/gauge independently reviewed in cloud; physical fit and repository merge pending.
- **References:** [www.bosch-sensortec.com](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf) · [www.bosch-sensortec.com](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf) · [supplied-sensors.md](supplied-sensors.md)

### HW-TRAFFIC — GERUI T-shaped 8 mm three-colour LED module

**School baseline** · SC-007, ENG-001 · School-supplied category: yes · Actual count: ≥ 1 · Ordered product, 8 per listed pack; ordered/received totals unknown · On hand — no buy.

- **Evidence:** School baseline calls for LED traffic light; owner ordered listing shows pack of 8. At least one actual matching module photographed; no pack inventory/total delivery count confirmed.
- **Function / interface:** Shows backend ventilation recommendation visibly. Label order G/Y/R/GND, three apparent resistors, likely common return (unverified); catalog 3.3–5 V, advertised 13/13/25 mA.
- **Compatibility and acceptance:** Confirm polarity, series resistances and current; independent external drive, fail-off and observed red/yellow/green/off; DO NOT connect directly to GPIO.
- **Owner / next action:** No repeated photos or duplicate module purchase. Verify fit and safe external driver before owner wiring. **CAD:** TAK-MECH-001 v0.1.1; intended repo location `mechanical/components/v0.1.1` (merge not yet verified); `exports/traffic-light-reference.stl`, `exports/traffic-light-fit-coupon.stl`; proxy/gauge independently reviewed in cloud; physical fit and repository merge pending.
- **References:** [www.amazon.de](https://www.amazon.de/dp/B0F5PXL3RM) · [traffic-light.md](traffic-light.md)

### HW-ENS-AHT — ARCELI ENS160+AHT21 combined breakout

**Stretch/optional** · ENG-001, ENG-002 · School-supplied category: not listed · Actual count: Unknown · Ordered product, 2 per listed pack; ordered/received totals unknown · Await delivery confirmation.

- **Evidence:** Owner ordered listing ASIN B0CRTRL54T, two-module package; real delivery/board markings/verified quantities unknown.
- **Function / interface:** Optional VOC-related estimated equivalent CO₂/eCO₂, TVOC and indicative indoor index; AHT21 temperature/RH for ambient compensation. Not direct CO₂. Chip I²C addresses ENS160 0x52/53 and AHT21 0x38 fixed; example labels VIN/3V3/GND/SCL/SDA/ADD/CS/INT; actual breakout supply/logic unknown.
- **Compatibility and acceptance:** First verify actual module/photos and regulator/logic; one initially, second as spare only if received; dual AHT21s conflict on same bus; verify readiness/compensation/heat, no automatic new MQTT schema or control metric.
- **Owner / next action:** Only this remaining actual board photo when available; leave disconnected until verified; optional stretch decision separate. **CAD:** not modelled; optional heated-sensor position to be engineered; actual breakout and plug/thermal envelope pending.
- **References:** [www.amazon.de](https://www.amazon.de/dp/B0CRTRL54T) · [www.sciosense.com](https://www.sciosense.com/wp-content/uploads/2023/12/ENS160-Datasheet.pdf) · [www.aosong.com](https://www.aosong.com/userfiles/files/media/Data%20Sheet%20AHT21.pdf) · [ordered-item-02.md](ordered-item-02.md)

### HW-JUMPERS — Insulated jumper wires / mating connectors

**School baseline** · SC-001, SC-007, ENG-001 · School-supplied category: yes · Actual count: ≥ 1 (owner-reported) · No additional order reported · Top up only if short.

- **Evidence:** Owner reported a couple of jumper wires on hand (26 Dec); exact count, connector genders and lengths unknown; willing to order needed lengths.
- **Function / interface:** Approved signal, supply/common-reference connections and strain relief. Provisional insulated 2.54 mm female–female and female–male jumper connections for male Pi/module headers and breadboard; short male–male interconnect for bench junctions. Confirm actual terminal fit.
- **Compatibility and acceptance:** Route determines final lengths/genders/count; keep direct signal leads short, avoid exposed shorts and verify strain relief. Bench 20 cm leads are planning quantities, not a final enclosure measurement.
- **Owner / next action:** Use existing suitable leads first; top up from the bench checklist only if missing. Exact final installed harness lengths/driver cables wait for approved pin map/route.
- **References:** [requirements-matrix.md](../requirements-matrix.md) · [supplied-sensors.md](supplied-sensors.md) · [traffic-light.md](traffic-light.md)

### HW-DHT-PULLUP — AM2302 data pull-up resistor / reviewed harness

**Baseline support** · SC-001, ENG-001 · School-supplied category: not listed · Actual count: Unknown · No additional order reported · Required if absent.

- **Evidence:** Bare sensor; ASAIR manual recommends typical 5.1 kΩ short cable; owner can order exact resistor/mating requirements but existing resistor stock unknown (26 Dec).
- **Function / interface:** Restores the bidirectional data line to idle-high at the same 3.3 V rail. One external 5.1 kΩ axial through-hole resistor (±5% or better, ≥0.125 W; ordinary 0.25 W is suitable for the 3.3 V pull-up), if no approved existing pull-up in harness.
- **Compatibility and acceptance:** Do not add if the reviewed harness already has a suitable pull-up. Never 5 V signal; resistor selection and fault checks before wiring.
- **Owner / next action:** Recommended order-ready if absent: one 5.1 kΩ 0.25 W resistor, ±5% or better; one optional spare. Do not duplicate an existing suitable pull-up.
- **References:** [www.aosong.com](https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf) · [supplied-sensors.md](supplied-sensors.md)

### HW-LED-DRIVER — External 3-channel LED driver and per-branch limiting

**Baseline support** · SC-007, ENG-001 · School-supplied category: not listed · Actual count: Unknown · No additional order reported · Design, then confirm stock.

- **Evidence:** Actual LED photo and seller currents; no safe driver or suitable existing stock yet identified. Owner willing to order an external driver if required (26 Dec); no order placed.
- **Function / interface:** Carries LED load instead of GPIO; 3 independently driven levels and fail-off bias. Three separately controlled channels with verified 3.3 V logic compatibility, default-off on reset/high-Z, no 5 V backfeed, and source/sink switching appropriate to verified polarity; design candidate rating ≥50 mA continuous/channel (margin on seller's 25 mA, not current limiting).
- **Compatibility and acceptance:** External stage required by conservative design. Confirm actual branch polarity, resistor paths, worst-case current and appropriate load supply; candidate 50 mA/channel capability and simultaneous-fault supply margin do not authorize current. Select exact part/limiting/default-off components only after independent electrical review. Never direct GPIO.
- **Owner / next action:** Wait for reviewed actual LED topology/current before ordering exact driver and extra resistors. Owner has offered to order if required; not proof of purchase/stock. **CAD:** TAK-ENC-001 v0.1.0 returned; v0.1.1 independently accepted concept-only; driver component size/supply/heat and clearance unknown; serviceable electronics bay required.
- **References:** [www.raspberrypi.com](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) · [traffic-light.md](traffic-light.md)

### HW-MOUNT-HARNESS — Breadboard / insulated interconnect mounting as appropriate

**Baseline support** · ENG-001 · School-supplied category: not listed · Actual count: Unknown · No additional order reported · Bench junction if absent.

- **Evidence:** Owner can order exact connector/mating requirements if needed; existing breadboard/terminal stock and final design remain unknown (26 Dec).
- **Function / interface:** Secure pull-up/driver and approved harness connections; initial prototype may use breadboard, final enclosure needs properly supported insulated joints. Mating reviewed wire/driver parts and insulated supports, access to service.
- **Compatibility and acceptance:** Use existing suitable solderless breadboard/approved equivalent for safe temporary pull-up junction; final enclosed interconnect after driver and actual plug/thermal/strain-relief review. No live loose wiring.
- **Owner / next action:** One modest solderless breadboard, e.g. 400 contact points, if no suitable existing equivalent; no final harness or driver mounting purchase from approximate CAD.
- **References:** [supplied-sensors.md](supplied-sensors.md) · [traffic-light.md](traffic-light.md)

### HW-COOLING — Installed cooler / heatsink / fan (if any)

**Baseline support** · ENG-001, ENG-002 · School-supplied category: not listed · Actual count: Unknown · No additional order reported · Check existing stock.

- **Evidence:** Pi connected/working; installed cooler model, presence, height and power not established.
- **Function / interface:** Protect Pi performance under sustained load; isolate heat from room-air sensor bay. Existing compatible passive or active cooler if present; verify mounting and suitable supply; no guessed GPIO fan wiring.
- **Compatibility and acceptance:** Assess actual installed cooler envelope, airflow and temperatures; choose additional cooling only if justified by measured thermal test.
- **Owner / next action:** Report existing cooler height/extent at fit check if present; no automatic purchase. **CAD:** TAK-ENC-001 v0.1.0 returned; v0.1.1 independently accepted concept-only; actual top/side cooler/plug envelope required.
- **References:** [www.raspberrypi.com](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/specifications/) · [datasheets.raspberrypi.com](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) · [supplied-sensors.md](supplied-sensors.md)

### HW-MECHANICAL — 3D-printed enclosure, fasteners, standoffs, vented ambient bay

**Stretch/optional** · ENG-001, ENG-002 · School-supplied category: not listed · Actual count: Unknown · No additional order reported · Design, then confirm stock.

- **Evidence:** Takumi's component/coupon CAD v0.1.1 reviewed as draft geometry; Ritsu returned enclosure v0.1.0 on approximate AM2302 and BME/BMP attached-connector interference. Ritsu independently accepted v0.1.1 as concept-only; actual measured fit and printing remain pending; no physical print or fit accepted. Owner assigned physical printing to Teampartner 3D-Druck (26 Dec); equipment availability and actual print still unverified.
- **Function / interface:** Safe removable enclosure, separate room-air sensing and Pi exhaust, strain relief and LED visibility. Pi4 mechanical drawing; measured holes, connector clearances, insulating fasteners/clearances.
- **Compatibility and acceptance:** Confirm measured module/installed plug clearances, fastener dimensions, printer/material/nozzle/profile and exact-version independent geometry and slicer QA. Release each print only after these gates and the scoped authorization; no real print yet. Dry-fit cooled coupon unpowered, then verify actual fit and thermal performance before final installation. Do not select fasteners from photo estimates.
- **Owner / next action:** Teampartner 3D-Druck owns physical printing and assigned printer-preparation task; no new parallel request. Existing fit-measurement action provides hardware dimensions; await approved exact CAD, actual dimensional evidence, slicer and Ritsu QA before printing. No purchase or duplicate task. **CAD:** TAK-ENC-001 v0.1.0 returned; v0.1.1 independently accepted concept-only; intended repo location `mechanical/enclosure/v0.1.1` (merge not yet verified); not physically measured, printed or validated; returned v0.1.0 preserved; Ritsu accepted v0.1.1 as concept-only, not fit or print release.
- **References:** [datasheets.raspberrypi.com](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) · [supplied-sensors.md](supplied-sensors.md) · [traffic-light.md](traffic-light.md)

### HW-VERIFY-TOOLS — Suitable verification access: multimeter, current-limited test supply, reference ambient meter

**Baseline support** · ENG-001, ENG-002, SC-001, SC-007 · School-supplied category: not listed · Actual count: Unknown · No additional order reported · Meter/supply access — no buy.

- **Evidence:** Owner confirmed access to a multimeter and current-limited laboratory supply on 26 Dec; no ownership/count, ratings or measured data inferred; ambient reference meter and qualified test window still unverified.
- **Function / interface:** Enables qualified disconnected-board checks, verified current/supply, and comparative mounted versus free-air temperature/RH evidence. Separately rated electrical measurement equipment; conditional isolated low-voltage test source; optional ambient reference.
- **Compatibility and acceptance:** Use confirmed tool access only in a reviewed, supervised measurement window. Verify equipment suitability; no guessed resistor/rail/current, no deliberate hazardous exposure. Reference ambient measurement remains later acceptance work.
- **Owner / next action:** No repeat meter/lab-supply stock question or purchases; arrange approved actual checks and reference ambient access when needed.
- **References:** [supplied-sensors.md](supplied-sensors.md) · [traffic-light.md](traffic-light.md)

### HW-RECOVERY-MEDIA — Compatible spare storage / card reader / backup destination

**Stretch/optional** · SC-004, SC-010, SC-012, ENG-002 · School-supplied category: not listed · Actual count: Unknown · No additional order reported · Confirm access; borrow if possible.

- **Evidence:** Synthetic database backup/restore verified in cloud; actual spare media and local backup destination unknown.
- **Function / interface:** Fresh partner install and safe reproducibility/rollback, offline recovery without touching original media. Correct boot media/card reader or reviewed equivalent; approved private backup path.
- **Compatibility and acceptance:** Select only after storage inventory/partner needs. Never erase existing boot media or share credentials/database in public repository.
- **Owner / next action:** Partner confirms own media and backup access; no spare purchase until justified.
- **References:** [www.raspberrypi.com](https://www.raspberrypi.com/documentation/computers/getting-started.html) · [installation-de.md](../installation-de.md) · [2026-12-25-storage-retention-recovery.md](../evidence/2026-12-25-storage-retention-recovery.md)

## Inventory upkeep and handover

1. At every **actual** hardware self-review, Hotaru checks new receipt photos/stock confirmations, platform facts, changes to CAD, compatibility, component failures and any approved scope/purchase decisions. Reconcile this table and JSON only when facts change; a missing count stays unknown. Do not stage irrelevant no-change edits. A no-change check is reported privately in the review, not a fictional stock event.
2. Keep stable IDs. Update `inventory_version` and date in both files for substantive changes; use source/observation date and sanitized evidence in each changed entry, preserving prior Git revisions. The JSON is the canonical structured record; keep Markdown readable and consistent. `minimum_on_hand: null` is unknown, `school_supplied: true` only marks the brief category, `order_status: owner_reported_ordered` does not mean received, `qty_ordered: null` remains unknown. Explicit `required_qty_per_build` is a planning requirement, not authority to buy. CAD links are candidate labels/intended repo paths until actual merge, then replace with verified links.
3. Independently validate the edited inventory against current part records, available actual evidence and release checkpoint before publishing. Any stock gap that truly needs owner action goes through Kiwi’s private owner board with one stable ID, supporting evidence, exact quantity and reason when known. Consolidate overlapping requests; no repeat photos, duplicate orders or purchases based on assumptions.
4. Hotaru hands electrical/stock gates to Takumi (geometry and heat/connector constraints), Shigure (driver identity and independent measurements), Ritsu (pre-power sign-off and observed test evidence) and Koyori (graded scope and reproducibility). Receiver confirms or returns concrete issues, then Kiwi decides acceptance, follow-up, or escalation. Documentation does not authorize hardware access, live testing or checkout.

### Revision history

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-26 | Initial reconciled inventory from school category list, actual Pi read-only identity and actual module photos; separate ordered stock from receipt, required/conditional gaps and optional extensions; reference reviewed component CAD proxies, pending actual fit. |
| 1.0.1 | 2026-12-26 | Owner clarified teammate physical printing responsibility and assigned printer-prep task. Existing stock/fit requests remain; enclosure v0.1.0 returned on approximate attached connector clearance; v0.1.1 corrective draft awaits independent acceptance. No stock, receipt or print claim changed. |
| 1.0.2 | 2026-12-26 | Kazane read-only inspection confirms installed MMC boot/storage medium and capacity, no duplicate owner action or purchase; prior v1.0.1 quantities for other entries unchanged. |
| 1.0.3 | 2026-12-26 | Owner reports original PSU, a few jumpers and meter/current-limited lab supply access; exact ratings/genders/counts and other stock unresolved. Order-ready small bench checklist and conditional driver route/timing added. Ritsu accepted enclosure v0.1.1 concept-only. No new receipt/order, print or hardware action. |
