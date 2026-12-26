# ClassPi — first-power and physical acceptance worksheet

**HW-ACCEPT-001 v0.1.1 · Template · 26 December 2026 · Hotaru → Ritsu, Shigure, Takumi, Koyori and Kiwi**

Supports [ENG-001 and ENG-002 / SC-001, SC-007, SC-009](../requirements-matrix.md) and [HW-01, HW-02, HW-03](../test-plan.md). Copy this template for **one exact build and test window**; never fill a result from a catalog, photo, mock API, geometry proxy or an invented observation. Every row starts **UNRESOLVED**. A completed worksheet is evidence, not permission to wire, energize GPIO, command LEDs, purchase parts or print.

The project owner performs the actual assembly/wiring only in a separately authorized, independently reviewed window; the authorized teammate handles physical printing only after separate CAD/fit/profile/slicer QA and approval. Ritsu reviews and verifies evidence independently; Hotaru does not self-certify. Kiwi coordinates approvals and stop/rollback. Protect the current working Pi and mock history. Keep completed sensitive evidence privately; send Koyori a sanitized summary with role labels, exact version, observed scopes, limitations and evidence references. Do not copy serials, secrets, private photos or personal/network details into public records.

## 0. Evidence vocabulary and build identity

Use the following status values: **UNRESOLVED** (default), **BLOCKED** (give exact missing gate), **FAIL** (actual observed result and stop/return), **PASS — scoped observation** (record exact observation and independent review). Use **NOT APPLICABLE** only for an explicitly reviewed optional exclusion, never for a mandatory missing input. Record observation mode: `document/photo`, `isolated bench measurement`, `mock fixture`, `actual device`, or `owner-witnessed physical output`. No `PASS` merely because an earlier phase passed or because a checkbox was marked. On any conflict stop, isolate/de-energize safely under the agreed procedure, preserve evidence and return to Kiwi/Hotaru/Ritsu. No repeated power cycling as troubleshooting.

| Build/evidence field | Entry (fill, do not infer) |
|---|---|
| Worksheet copy ID / UTC date and approved test-window reference | [not recorded] |
| Exact repo commit and release-candidate version / adapter implementation revision | [not recorded] |
| Inventory version / relevant BOM IDs / actual part notes revision | [not recorded] — see [living inventory](inventory.md) / [JSON](inventory.json) |
| Exact wiring diagram, pin map/netlist and revision / reference to reviewed safety checks | [not recorded; no approved pin map assumed] |
| Exact mechanical package/revision, source/export hashes, real mounted fit status | [not recorded; concept or reference geometry is not fit/print acceptance] |
| Actual Pi model/revision and PSU label/reference, stored-state/recovery path verified | [not recorded] |
| Physical assembly operator (role), independent reviewer (Ritsu), witness (role), Kiwi window approval reference | [not recorded; keep identifying signatures in approved private record] |
| Actual measurement instruments, suitability/range, conditions and procedure reference | [not recorded; reported access to meter/current-limited supply is not a measurement] |
| Event/record mode, isolated broker/provider configuration if approved, capture cadence | [not recorded; mock and actual remain separate; no school MQTT authorization inferred] |
| Relevant source documents/approved datasheets and adequacy of breakout evidence | [not recorded] |

## 1. Stage A — disconnected parts, proposed electrical plan

Design review only while wiring is unpowered and actual circuits disconnected. No generic wiring assumption. The known part labels and source limits below are reference expectations, not measured properties. Establish real orientation against the actual board/drawing. Do not attach host signals until isolated Stage B is complete and G2 explicitly approved for that exact harness. Stage C is limited actual device identification only after G2; G3 physical acquisition/LED commands remain separately gated.

| Gate / exact BOM ID | Required proof and source reference | Actual observed / proposed value, units and evidence | Status |
|---|---|---|---|
| A1 · HW-PI4, HW-PSU, HW-BOOT | Confirm actual Pi model/rev, supply label rated output in V/A and approved peripheral budget; record no conflicting service/history and safe isolation/rollback plan. Pi GPIO **3.3 V only**, no 5 V signal, no GPIO-as-power. No assumption existing PSU nameplate was read. | [not measured/recorded] | UNRESOLVED |
| A2 · HW-AM2302, HW-DHT-PULLUP, HW-JUMPERS | ASAIR AM2302 identity, manufacturer front-view pin numbering: 1 VDD, 2 bidirectional DATA, 3 NC open, 4 GND. Proposed regulated 3.3 V rail and typical 5.1 kΩ pull-up to same rail, actual resistor/harness evidence; maker limit ≤1 m at 3.3 V. Dedicated free GPIO assignment must be reviewed, not guessed. See [supplied sensor gate](supplied-sensors.md). | [mark orientation reference, intended supply V, measured/resolved resistance Ω, installed wire length mm, pin map revision; not recorded] | UNRESOLVED |
| A3 · HW-BOSCH-280, HW-JUMPERS | Actual GYBMEP board label VIN/GND/SCL/SDA; confirm actual VIN rating, regulator path, logic translation if any, pull-up destinations/parallel resistances and reference ground. Bosch chip data sheet is not breakout proof. Standard Pi I²C host labels only after approved map. Do **not** power unknown VIN or label as BME280 by appearance. | [matching maker schematic or qualified board-inspection results, resistor Ω/rail, planned input V; not recorded] | UNRESOLVED |
| A4 · HW-TRAFFIC, HW-LED-DRIVER, HW-MOUNT-HARNESS | Inspect actual G/Y/R/GND, common terminal and each branch/resistor path unpowered; record polarity and resistance as verified or unresolved. LED seller currents are not measured; no direct GPIO. Choose independent source/sink stage, safe load rail, per-branch limiting, reset/high-Z default-off, no backfeed, and worst-case tolerance/current/thermal budget. See [traffic-light gate](traffic-light.md). | [unpowered continuity/polarity/resistor evidence, Ω, topology, proposed driver datasheet/revision, intended V and limits mA; not recorded] | UNRESOLVED |
| A5 · HW-ENS-AHT (optional) | If included only after separately approved scope, real breakout identification, safe VIN/regulator/logic/pull-up paths, address conflict check and heater placement. Estimated eCO₂ is not direct CO₂; never replace mandatory BME/DHT. Pending part may remain excluded. | [actual scope/approval or exclusion reason; not recorded] | UNRESOLVED |
| A6 · HW-MECHANICAL, HW-COOLING, HW-JUMPERS | Actual body, installed plug/wire bend, driver, fastener and cooling envelopes; isolated ambient room-air bay, unobstructed sensing surface, no pressure/heat path, no shorts/strain; independently reviewed measured fit and approved print if applicable. Proxies and slicer checks are not physically mounted proof. | [CAD revision, measurements mm, witness, print/fit approval/evidence or separately reviewed bench scope; not recorded] | UNRESOLVED |
| A7 · HW-VERIFY-TOOLS | Qualified procedure and suitably rated meter/current-limited test supply available; separate scope for disconnected checks and isolated bench power; confirm test reference and limitations. | [equipment/range/conditions, test-procedure reference, supervision, approvals; not recorded] | UNRESOLVED |

### Stage gates — sign off separately; no blanket authorization

| Gate | Required independent decision / scope | Hotaru technical review ref | Ritsu independent review ref | Kiwi authorization / operator / time / permitted scope | Result |
|---|---|---|---|---|---|
| G0 · Stage A only | Confirm safe scope for disconnected inspection; unknown map/rail/circuit remains blocked. | [not recorded] | [not recorded] | [not recorded] | UNRESOLVED |
| G1 · Isolated bench measurement only | After adequate A gates, approve specific standalone power/measurement circuit and conservative supply/current limits, Pi signal and power disconnected. Unresolved topology/ratings means no energizing that branch. No scope beyond stated test. | [not recorded] | [not recorded] | [not recorded] | UNRESOLVED |
| G2 · Actual Pi harness and limited identification | Independently approve measured safe rails/logic/polarity, exact pin map/driver and isolation; owner wires with all relevant supplies off. Approve only specified initial identification/read path, separate from LED commands or full live operation. | [not recorded] | [not recorded] | [not recorded] | UNRESOLVED |
| G3 · Physical acquisition and LED verification | Confirm valid device identities and safe installed path; separately approve actual sensor reads and applicable diagnostic/automatic output sequence with stop/restore. No live or broker publish implied by G1/G2. | [not recorded] | [not recorded] | [not recorded] | UNRESOLVED |
| G4 · Physical fault/placement/recovery | Separate approval of safe power-off change, thermal/fit procedure and supported recovery; no deliberately damaging fault or hot unplug. | [not recorded] | [not recorded] | [not recorded] | UNRESOLVED |

## 2. Stage B — measured pre-host electrical proof (only after G1)

Record measured results under the exact separately approved isolated setup and instrument/supply settings. No host signals or Pi power connected to a device under standalone test; no unknown VIN/LED rail energized. A measured voltage/current without circuit, limits and reference is insufficient. Independent Ritsu confirmation required before G2. Values below are not commands or prescribed test limits.

| Gate / BOM ID | Proof and unit | Reviewed intended/rated range / evidence | Actual measured with setup/uncertainty/time | Result |
|---|---|---|---|---|
| B1 · HW-PSU, HW-PI4 | Actual supply label/available headroom and approved rail/reference in V/A; no GPIO power use. | [not set] | [not measured] | UNRESOLVED |
| B2 · HW-AM2302, HW-DHT-PULLUP | Supply V, data idle level V and actual pull-up Ω to same approved 3.3 V rail; NC open; trace confirmed. | [not set] | [not measured] | UNRESOLVED |
| B3 · HW-BOSCH-280 | Breakout VIN and regulator output V, host-facing idle SDA/SCL V, pull-up rail and equivalent resistance Ω. No 5 V signal or backfeed. | [not set] | [not measured] | UNRESOLVED |
| B4 · HW-TRAFFIC, HW-LED-DRIVER | Verified common terminal/polarity and driver source/sink selection; approved load supply V, worst-case current limit per channel mA, independent measured current red/yellow/green mA if test allowed; onboard and external resistance Ω, tolerance/power margin, off-state and reset/high-Z safe-logic evidence. | [not set] | [not measured] | UNRESOLVED |
| B5 · HW-ENS-AHT if included | Actual regulator/core/host-facing levels V, pull-up/load topology and bus sharing readiness; no guessing from chip specs. | [not set] | [not measured] | UNRESOLVED |
| B6 · installed reference and protection / HW-JUMPERS | Approved ground/isolation scheme, continuity to intended endpoints, no power/return short, no exposed conductor contact, current limiting as verified. | [not set] | [not measured] | UNRESOLVED |

### Actual point-to-point wiring map record (fill from reviewed design only)

For every conductor, copy exact endpoints from the reviewed wiring document; include physical header position and BCM function only if confirmed. **No default wiring, GPIO numbers or power connections are supplied here.** Expand rows as required. Verify unpowered work before applying any power. G2/G3 remain unresolved until the applicable reviewer signs the exact configuration.

| Net ID / BOM IDs | Source connector label / physical position / BCM (if applicable) | Destination label and actual pin | Signal or rail / expected units/levels | Wire/connector and verified route | Reviewer evidence | Result |
|---|---|---|---|---|---|---|
| [not assigned] | [not assigned] | [not assigned] | [not assigned] | [not measured] | [not recorded] | UNRESOLVED |
| [not assigned] | [not assigned] | [not assigned] | [not assigned] | [not measured] | [not recorded] | UNRESOLVED |

## 3. Stage C — limited device identification (only after G2)

- `HW-BOSCH-280`: verify actual I²C address at the approved host interface and read identification register **0xD0** in the separately scoped bring-up. Require **0x60** for BME280. Production BMP280 **0x58** (sample variants 0x56/57) cannot measure RH and is not acceptable as the mandatory second RH source. An I²C address/pressure reading alone is not chip identity. On mismatch, preserve actual ID and return to Hotaru/Kiwi; no BME driver claim, no sensor substitution or purchase. See [Bosch source](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf#page=26).
- `HW-AM2302`: confirm actual part/approved harness, fresh conversion and checksum-aware driver path. Wait >2 s from power-up, ≥2 s between starts, prime and reject unproven previous/cached conversion; verify actual physical transport separately from simulation. See [ASAIR source](https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf).
- Optional module: use only its approved scope and actual verified ID, bus topology and ready/compensation/heat gates. Failure cannot replace mandatory sensors or authorize school topic changes.

| Gate / BOM | Actual address/ID/driver reference / observed evidence | Status |
|---|---|---|
| C1 · HW-BOSCH-280 | Address [not read], ID register value [not read], expected BME280 0x60; actual driver revision [not recorded] | UNRESOLVED |
| C2 · HW-AM2302 | Actual approved pin map/reference, fresh transport/timing/checksum observations and driver revision [not recorded] | UNRESOLVED |
| C3 · HW-ENS-AHT optional | [not verified / approved optional exclusion not recorded] | UNRESOLVED |

## 4. Stage D — HW-01 physical independent measurements (only after G3)

Minimum five scheduled actual captures **per mandatory sensor**. Keep independent timestamps, sample IDs, metric values, units and quality/error codes; write null + status for unavailable/invalid metrics, never substitute from the other source or write fake fresh samples. Record physical placement, conditions, reference instrument if available, tolerance discussion and timestamps separately. Source numeric guards from [sensor contract](../sensor-contract.md) are DHT22 temperature −40..80 °C/RH 0..100 %, BME280 temperature −40..85 °C/RH 0..100 %/absolute pressure 300..1100 hPa. These guards are not accuracy specifications or a required room test excursion.

| Round | DHT22 attempt timestamp/sample ID | DHT22 temp °C / RH % / qualities/error | BME280 attempt timestamp/sample ID | BME280 temp °C / RH % / abs. pressure hPa / qualities/error | Evidence ref, placement and result |
|---|---|---|---|---|---|
| 1 | [not observed] | [not observed] | [not observed] | [not observed] | UNRESOLVED |
| 2 | [not observed] | [not observed] | [not observed] | [not observed] | UNRESOLVED |
| 3 | [not observed] | [not observed] | [not observed] | [not observed] | UNRESOLVED |
| 4 | [not observed] | [not observed] | [not observed] | [not observed] | UNRESOLVED |
| 5 | [not observed] | [not observed] | [not observed] | [not observed] | UNRESOLVED |

HW-01 independent result and evidence summary: **UNRESOLVED**. Physical measurement, timestamp/freshness, range validation and actual firmware capture count must all be observed; storage/UI evidence alone is not hardware evidence.

## 5. Stage D — HW-02 physical traffic-light parity (only after G3)

After separately approved wiring/driver checks, record diagnostic colors and actual visual observation **per command**, including off. Command/write result alone does not establish emitted light or physical off. Do not energize multiple channels or infer a color from GPIO. Never collect intentional unsafe thresholds or bypass the driver. Restore prior reviewed settings/lifecycle when the approved test ends.

| Diagnostic expected | Exact command/decision ID | Command status / error / attempt UTC time | Actual owner-witnessed color/off and UTC time | Witness/evidence and result |
|---|---|---|---|---|
| Red | [not executed] | [not observed] | [not observed] | UNRESOLVED |
| Yellow | [not executed] | [not observed] | [not observed] | UNRESOLVED |
| Green | [not executed] | [not observed] | [not observed] | UNRESOLVED |
| Off / safe lifecycle | [not executed] | [not observed] | [not observed] | UNRESOLVED |

Next demonstrate automatic policy parity, separate from diagnostics. Record actual observed fresh source metrics and valid, **approved** temporary threshold revision, dashboard recommendation and exact same decision ID, then witnessed color. If a level cannot safely be generated, mark it blocked/unresolved: diagnostic-only illumination is not proof of automatic policy.

| Automatic expected | Approved settings rev / independent source sample IDs and actual values | Dashboard desired level + decision ID / timestamp | LED adapter command result + same ID / timestamp | Actual witnessed color + time and result |
|---|---|---|---|---|
| Red | [not recorded] | [not observed] | [not observed] | UNRESOLVED |
| Yellow | [not recorded] | [not observed] | [not observed] | UNRESOLVED |
| Green | [not recorded] | [not observed] | [not observed] | UNRESOLVED |
| Restore original approved settings / safe stop | [not recorded] | [not observed] | [not observed] | UNRESOLVED |

HW-02 physical diagnostic status: **UNRESOLVED**. Automatic dashboard-to-observed-lamp parity status: **UNRESOLVED**. Settings restore status: **UNRESOLVED**.

## 6. Stage E — HW-03 controlled fault/recovery and mechanical placement (only after G4)

Use only the specifically approved safe fault/absence sequence with both sides de-energized before any physical disconnection or reconnection. Do not hot-unplug or deliberately short, induce excess heat, or introduce hazardous test substances. If safe physical test is unavailable, fixture-only checks may support software but mark physical test UNRESOLVED/BLOCKED. Keep stored raw attempts and null rows, actual latest/last-good times, independent surviving sensor, caution not false green, and recovery observed. Do not send test samples to the actual school broker unless separately authorized; pure isolated mapping is not publication.

| Scenario | Expected | Actual source IDs, UTC times/errors/nulls, retained history/last-good, surviving path, UI decision ID and observed output if approved | Result |
|---|---|---|---|
| DHT22 absence/fault then approved restoration | No stale-value freshness or fake raw sample; BME280 remains independent; non-green on unknown required input unless valid red; new verified capture on recovery. | [not recorded] | UNRESOLVED |
| BME280 absence/fault then approved restoration | No invented humidity/pressure; DHT22 independently usable; actual error and recovery timestamps; no green on unknown required input. | [not recorded] | UNRESOLVED |
| Mounted vs free-air at stable Pi idle/load, reviewed reference | Actual room temp/RH comparison from both sensors and reference, document conditions and repeated readings; no warmed exhaust, blocked vents, plug strain or hidden correction. Actual access and clearance check. | [not measured; exact candidate, dimensions in mm, temperatures °C/RH %, reference, conditions, evidence] | UNRESOLVED |

HW-03 physical status: **UNRESOLVED**. Mechanical mounted-fit and thermal status: **UNRESOLVED**; print authorization remains separately gated.

## 7. Review return / acceptance and grading evidence

No step here can replace a required measurement, role approval or actual physical observation. The completed private worksheet and sanitized public evidence may record actual PASS only against the exact scoped build. Use a new copy if wiring, sensor variant, driver, CAD geometry, runtime or approved scope changes materially; preserve previous failed/blocked results and reason.

| Role / receiver | Required disposition and exact artifact reference | Status |
|---|---|---|
| Hotaru | Actual reviewed part identities, safe wiring/revision, pre-host measurements and driver, open gaps, test instrumentation/limits. | UNRESOLVED |
| Ritsu | Independently verify exact version, each separately scoped authorization, pre-power checks and actual HW-01/02/03 evidence; explicitly accept or return with reasons. | UNRESOLVED |
| Shigure | Verify independent normalized metrics/status/timestamps/quality, fault history and single ventilation decision linkage; acknowledge no undocumented interface change. | UNRESOLVED |
| Takumi | Verify measured actual connector/thermal/strain-relief constraints and fit version; no final print or fit from concept pass. | UNRESOLVED |
| Koyori | Map observed evidence vs unresolved HW-01/02/03 and SC/ENG gates; preserve private/public boundary and dated evidence links. | UNRESOLVED |
| Kiwi | Review independent dispositions, approved action scopes, unresolved/blocked next steps and release checkpoint. No implied authority to energize, publish externally or purchase. | UNRESOLVED |

Related references: [inventory](inventory.md), [supplied sensors](supplied-sensors.md), [traffic-light board](traffic-light.md), [optional combined board](ordered-item-02.md), [sensor contract](../sensor-contract.md), [QA plan](../test-plan.md), [Pi GPIO guidance](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html), [release checkpoints](../release-checkpoints.md), and [engineering contracts](../engineering-contracts.md). Template is complete only as a review artifact; all actual hardware gates remain pending. Ritsu independently accepted original [v0.1.0 template-only](../evidence/hw-accept-v0.1.0.md.txt); v0.1.1 clarifies the Stage B → G2-before-host-attach → Stage C sequence and awaits exact editorial acknowledgment. No completed physical result or additional authorization.
