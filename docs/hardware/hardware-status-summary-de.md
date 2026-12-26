# Hardware-Übersicht und Gehäusekonzept

**26.12.2026 · Entwicklungsstand · Keine Freigabe zur Verdrahtung oder zum Druck.**

ClassPi benötigt die folgenden Komponenten. Vorhandene Teile, eine bestellte Komponente und ein erfolgreicher Hardware-Test sind unterschiedliche Nachweise; der technische Zustand wird separat geprüft.

| Komponente | Entwicklungsstand |
|---|---|
| Raspberry Pi 4 und USB-C-Netzteil | Raspberry Pi vorhanden, Netzteil vorhanden gemeldet. Versorgung und elektrische Voraussetzungen vor dem Hardware-Test prüfen. |
| DHT22 / AM2302 | Sensortyp anhand des Bauteils identifiziert. Echte Messung und sichere Verbindung ausstehend. |
| BME280 / BMP280-Modul | Platine identifiziert; der genaue Sensorchip und damit die zweite Luftfeuchtemessung sind noch zu bestätigen. |
| Rot-Gelb-Grün-LED-Modul | Modul identifiziert. Sichere Ansteuerung, tatsächliche Polarität/Stromaufnahme und physische Anzeige müssen geprüft werden. |
| Anschlussleitungen und weitere Bauteile | Erforderliche elektrische Eignung und die passenden Anschlüsse werden vor der Montage geklärt. |
| Optionaler Luftqualitätssensor | Eine mögliche Erweiterung; keine bestätigte Messung und keine Voraussetzung für das Pflichtprojekt. |

## 3D-druckbares Gehäuse

Das Gehäusekonzept in Version **0.1.3** liegt als nachvollziehbarer CAD-Quellcode mit unabhängig geprüftem Konzept vor. Es übernimmt die bereits geprüfte Geometrie aus Version 0.1.1 und verbessert die Nachvollziehbarkeit der digitalen Prüfung. Der Raspberry Pi und die Sensoren sollen thermisch getrennt bleiben, damit Abwärme des Computers die Raumluftmessung nicht verfälscht.

- [Aktuelles CAD-Konzept](../../mechanical/enclosure/v0.1.3/README.md)
- [Unabhängige digitale Konzeptprüfung](../../mechanical/enclosure/v0.1.3/QA-ACCEPTANCE.md)

Die unabhängig wiederholte [provisorische Steckerwegstudie](https://github.com/YumiRDF/Classpi/blob/273fbacecc46491413ed72f494d54051ac61f2f3/mechanical/studies/service-path-v0.1.0/README.md) prüfte starre Steckermodelle entlang angenommener Achsen. Im Modell waren die eingesetzten Stecker frei; bei einem angenommenen geradlinigen Abziehen um 3 mm überlappten sich die vereinfachten Steckerhüllen des AM2302- und des BME/BMP-Moduls mit der Sensorwanne. Das ist ein Hinweis auf möglichen Platzbedarf unter diesen Modellannahmen, kein Nachweis eines tatsächlichen Steckerwegs oder einer realen Kollision. Die geprüfte Gehäusegeometrie blieb unverändert. Tatsächliche Steckermaße, Kabelbewegung, Zugänglichkeit und Montagereihenfolge müssen vor einem physischen Passformtest geklärt werden.

**Noch kein fertiges Gehäuse:** tatsächliche Maße, Stecker-/Kabel- und Kühler-Freiräume, Drucktoleranzen, Druckprofil und der unbestromte Test eines kleinen Probedrucks sind noch zu klären. Die digitale Prüfung ist weder Nachweis der realen Passform noch Freigabe zum Druck. Es wurden dadurch keine zusätzlichen Teile bestellt und keine Hardware verändert.
