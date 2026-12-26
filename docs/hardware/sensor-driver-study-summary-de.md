# Sensor-Treiber: technische Machbarkeitsstudie

**26.12.2026 · Planung, kein Nachweis funktionierender Hardware.**

## Wozu brauchen wir Treiber?

Ein Treiber vermittelt zwischen Sensor und Programm. ClassPi braucht nicht nur Zahlen, sondern muss erkennen können, ob eine Messung aktuell, vollständig und gültig ist. Bei einem Fehler darf das Programm keinen alten Wert als neuen ausgeben.

| Sensor | Geplanter Ansatz | Offener Nachweis |
|---|---|---|
| DHT22 / AM2302 | Zunächst die dafür vorgesehene Linux-IIO-Schnittstelle prüfen. Der AM2302 kann die vorherige Messung zurückgeben; zusätzlich können Bibliotheken Werte zwischenspeichern. Das Programm muss eine neue Messung eindeutig erkennen und die Mindestabstände des Sensors beachten. | Funktion auf dem tatsächlich installierten Raspberry-Pi-System, zeitlich zusammengehörige Temperatur und Luftfeuchtigkeit, sichere Fehlerbehandlung. |
| BME280 | Den Sensor zuerst eindeutig identifizieren. Der BME280 misst auch Luftfeuchtigkeit, der BMP280 nicht. Alle drei BME280-Messwerte sollen aus derselben abgeschlossenen Messung stammen und mit den offiziellen Sensor-Korrekturfaktoren berechnet werden. | Tatsächlich verbauter Chip, sichere Verbindung sowie nachvollziehbare Messung von Temperatur, Luftfeuchtigkeit und Luftdruck. |

Beide Sensoren werden unabhängig behandelt. Wenn ein Messversuch fehlschlägt, soll der aktuelle Messwert als nicht verfügbar gekennzeichnet sein. Eine programmseitige Zeitüberschreitung beweist noch nicht, dass die Hardware freigegeben wurde. Diese Freigabe muss deshalb vor einem erneuten Zugriff eindeutig nachgewiesen werden.

## Ergebnis

Die Ansätze wurden anhand von Hersteller- und Treiberdokumentation verglichen. Dazu wurden ausschließlich lokal die Umrechnung von Messzeiten und ein simulierter blockierter Programmaufruf geprüft. Das ist eine begründete Empfehlung für weitere Entwicklung, kein bereits installierter oder funktionierender realer Treiber. Es wurden weder Sensoren angeschlossen noch Gerätedaten gemessen oder der Raspberry Pi umkonfiguriert.

## Primärquellen

- [AM2302 – Herstellerdatenblatt](https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf)
- [Raspberry Pi – Dokumentation der Device-Tree-Overlays](https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README)
- [Bosch Sensortec – BME280 Datenblatt](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf)
- [Bosch Sensortec – offizieller BME280 SensorAPI-Quellcode (v3.5.1)](https://github.com/boschsensortec/BME280_SensorAPI/releases/tag/bme280_v3.5.1)

Vor der Umsetzung müssen die tatsächlich installierten Treiberversionen, elektrische Voraussetzungen und Messergebnisse separat bestätigt werden.
