# Prüfnachweis: unabhängige Messwerterfassung

**26.12.2026 · Entwicklungsstand: Simulation, kein Hardware-Nachweis.**

## Ziel

ClassPi soll weiterhin die Werte des einen Sensors erfassen und Warnungen anzeigen können, wenn der andere Sensor nicht antwortet. Ein alter Messwert darf nicht als neue Messung erscheinen.

## Was wir geprüft haben

In einer getrennten Testumgebung mit simulierten Sensoren, temporärer SQLite-Datenbank und simulierter LED:

| Prüffall | Ergebnis der Simulation |
|---|---|
| Ein simulierter DHT22-Messvorgang blockiert. | Sechs BME280-Messungen wurden gespeichert; fünf davon nach Beginn der Blockierung. |
| Der letzte DHT22-Wert wird zu alt. | Die Lüftungsempfehlung wechselt auf Gelb. Ein bekannter, zu hoher Wert des anderen Sensors kann weiterhin Rot auslösen. |
| Eine Antwort kommt zu spät oder die Uhrzeit ändert sich während des Messversuchs. | Der Versuch wird korrekt gekennzeichnet. Keine nachträgliche Übernahme als frischer, gültiger Wert; kein zweiter Datensatz für denselben Versuch. |
| Der simulierte Messvorgang wird beim Beenden nicht freigegeben. | Der Test meldet einen blockierten Zustand statt einen erfolgreichen Stopp vorzutäuschen. Erst eine eindeutige simulierte Freigabe beendet diesen Zustand. |

Der Nachweis umfasst zwölf gezielte Tests; zusätzlich liefen 178 Tests und 24 Untertests der kombinierten isolierten Entwicklungsumgebung auf Python 3.12 und 3.13 erfolgreich. Die Prüfung wurde unabhängig wiederholt. Alle Messdaten und LED-Ergebnisse waren simuliert. Es wurden keine Messwerte an einen externen MQTT-Broker gesendet.

## Bedeutung und offene Schritte

Die Ergebnisse belegen das Verhalten des **separaten Testmodells zusammen mit dem korrigierten Backend-Entwicklungskandidaten**, nicht die Messvorgänge einer bereits installierten ClassPi-Version. Der eigentliche Sensorbetrieb wurde dafür nicht verändert. Vor dem Hardware-Einsatz sind die echten Treiber, sichere Verdrahtung, unabhängige Messungen, eine zuverlässige Freigabe der Hardware und ein Stopp-Test auf dem Raspberry Pi nachzuweisen. Die Funktion der physischen LED ist ebenfalls noch zu bestätigen.
