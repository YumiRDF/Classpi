# ClassPi group 04 · Component reference design TAK-MECH-001 v0.1.1

**Status: prototype CAD for review, not production-fit or electrical acceptance.**
Date: 26 December 2026. Author: Takumi, Mechanical Design & Enclosure.
Units: mm. Origin: centreline of package/PCB at its pin-exit edge; X across the width, Y along the board toward the mounting tab/top, Z outward from the back/underside datum. Negative Y represents protruding leads. Values below are nominal or estimated, not calibrated physical measurements. Never use a photo-scaled dimension to order mating fasteners or release the final enclosure. v0.1.1 corrects the v0.1.0 returned purple gauge: raised hole boss collided with the coarse rear-package proxy; see README / returned and revised CGAL checks.

## Ledger

| Component and datum | CAD value (mm) | Provenance / confidence |
|---|---:|---|
| ASAIR AM2302 overall moulded body X × Y × Z (excluding leads) | 15.4 × 25.3 × 7.8 | Manufacturer drawing Fig. 1 nominal; owner image confirms package family/form |
| AM2302 main body length and top mounting tab thickness | 20.1; 1.4 | Manufacturer drawing Fig. 1 nominal |
| AM2302 exposed pins / pitch | 7.5 ± 0.5 nominal tolerance; 2.54 | Manufacturer drawing Fig. 1 nominal |
| AM2302 tab hole diameter / Y from pin edge | 3.0 / 23.0 | Approximate visual placeholder; precise position/diameter pending |
| AM2302 pins and grille features | 0.55 pin square; visual rows/recesses | Appearance proxy only; no internal or pinout claims |
| GYBMEP BME/BMP280 PCB X × Y × thickness | 11.5 × 14.5 × 1.6 | Rough photo/grid estimate; thickness guessed; board variant unknown |
| BME/BMP280 mounting hole diameter and XY centre | 3.0; (-2.65, 11.4) | Rough photo estimate; measure position from adjacent edges |
| BME/BMP280 header pitch, protrusion, height | 2.54, 6.0, 2.6 above board | Generic/provisional geometry for a four-pin angle header, not measured |
| BME/BMP280 rear components | approx. 0.95 max below datum in proxy | Representative occupied zones only; leave larger clearance |
| GERUI traffic-light PCB length × maximum width | 56 × 21 | Seller catalog outer size; observed T outline approximately consistent with centimetre grid; verify actual bare PCB vs pins |
| GERUI PCB thickness | 1.6 | Placeholder, must measure |
| GERUI T base depth / centre stem width / head width | 8.5 / 5 / 13 | Photo-informed rough estimates |
| GERUI head starts at Y | 20.5 | Approximate from photographed silhouette |
| GERUI two mounting-hole X spacing / diameter / Y | 15.6 / 3.2 / 5.0 | Approximate photograph; exact hole geometry pending |
| GERUI lens diameter / flange diameter | 8.0 / 8.8 | 8 mm seller nominal, flange rough estimate |
| GERUI first lens centre Y / pitch | 27 / 12 | Approximate; lens centres green 27, yellow 39, red 51 |
| GERUI maximum nominal height from PCB underside | 11 | Seller catalog; model includes rear solder (~0.85 below datum) so overall assembly STL Z is ~11.79 |
| GERUI header pitch / bare pin protrusion | 2.54 / 7.5 | Generic/provisional geometry based on angle-header photos and pitch scaling |
| Coupon clearance per side / hole diametric allowance | 0.40 / 0.30 | Draft printer/fit parameter only; tune against actual printing and fastener |
| Purple gauge underside gap / nominal edge bearing | 3.0 / 0.6 | Trial only. v0.1.1 eliminates raised central boss after actual CAD proxy clash reproduced in v0.1.0. Lower plate hole serves only as visual locator, not a fastening point. Confirm real edges/rear packages before any contact. |

The camera grid is **not orthographic metrology**: component elevation, perspective, lens angles and shadows distort width/pitch, and not every edge lies on the mat plane. No serial numbers or raw owner photographs are included in this package. The LED labels visibly correspond to G/Y/R/GND, but this gives no safe-drive conclusion. Bosch board markings do not establish which sensor IC is populated; if the chip is BMP280, the mandatory second RH source is unavailable. Follow Hotaru's electrical validation before connection.

Sources:
- [ASAIR AM2302 technical manual v1.0, Fig. 1](https://aosong.com/uploadfiles/2025/04/20250417105409216.pdf#page=1).
- [Official Pi 4 Model B mechanical drawing](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf), for later enclosure stage only: 85 × 56 PCB and 58 × 49 mounting centre spacing.
- [Bosch Sensortec BME280](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf), [BMP280](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf) datasheets concern the chip, not the breakout dimensions.
- Owner-supplied AM2302, GYBMEP and GERUI module photographs kept privately; product listing and earlier electrical gate documented by Hotaru under docs/hardware/traffic-light.md in the project.

## Minimum owner measurements before final mount/release

Power off; measure with callipers if available. A ruler next to the object in a perpendicular photo is adequate for rough planning, not a fit claim. Do not bend or probe bare pins. Prefer one table of numeric values. Never expose package serials in public documentation.

| Item | Confirm |
|---|---|
| AM2302 | Tab hole diameter and centre-to-top edge; installed connector/wire envelope when jumper housing attached; any fit concern with nominal 15.4×25.3×7.8 |
| Purple PCB | Actual PCB width, length, thickness; hole diameter, hole centre to nearest side and top edge; highest feature above and below PCB; header projection with plug, cable exit direction |
| LED PCB | Actual board length (no pins), T-base width and depth, stem and head width, locating hole diameter and centre pitch, Y from pin edge; LED centre pitch and first-centre position; maximum lens height from board; connector height/protrusion incl. jumper housing |
| Later enclosure | Pi installed cooling hardware and connector envelopes, desired cable exits; printer bed/nozzle, material, screw choices, whether removable external LED is required |

Only owner performs physical handling, dry-fit, printing and wiring. Do not add a purchasing requirement or request repeat photos unless a fit problem cannot be resolved from these values/coupon.

## Integration
No changes to live sensor setup from CAD. Wall, ventilation and cable design must not trap warmed Pi air in sensor sampling bay. Keep the AM2302 grille and side channels fully unobstructed; no adhesives or foam contacting the sensor. No pressure on Bosch chip's metal cap; pressure opening exposed to room air. PCB support at verified hole or component-free edge only. Maintain serviceability, short sensor cables and proper strain relief as agreed with Hotaru. Verify optional ENS160's heated package isolation and any required guard separately when its actual board arrives. Use removable panel and separate driver location for the traffic light; Hotaru approves electrical driver, voltage, current and polarity outside heated sensor bay.
