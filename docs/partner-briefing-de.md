# ClassPi – Projektstand für unseren Teampartner

**Stand: 25. Dezember 2026 · Gruppe 04 · Marktplatz: 29. Januar 2027**

Hi! Hier ist der aktuelle Stand unseres Smart-Classroom-Projekts, damit du schnell einsteigen kannst.

## Was bauen wir?

Unser Raspberry Pi 4 soll das Raumklima überwachen. Zwei Sensoren (DHT22 und BME280) liefern unabhängig voneinander Temperatur und Luftfeuchtigkeit. Der BME280 misst zusätzlich den Luftdruck. Die Messwerte sollen auf einer Webseite am Handy oder PC zu sehen sein, gespeichert und als Diagramme ausgewertet werden. Eine LED-Ampel soll uns zeigen, wann Lüften sinnvoll ist. Dazu kommen Wetterdaten von Open-Meteo und das Senden der rohen Messwerte an den MQTT-Server der Schule.

## Was ist schon fertig?

Wir haben einen **lauffähigen Software-Prototyp mit simulierten Messwerten** entwickelt:

- Der Programmcode für den Pi läuft bisher auf einem Testrechner, liest dort zwei getrennte virtuelle Sensoren aus und speichert die Werte in einer kleinen Datenbank (SQLite).
- Die Webseite kann Messwerte, Historie, Statistiken und eine Lüftungsempfehlung anzeigen. Temperatur- und Luftfeuchtigkeitsgrenzen sind im autorisierten Testbetrieb einstellbar.
- Eine simulierte LED-Ampel erhält dieselbe Empfehlung wie die Webseite. Fehlende Messwerte werden nicht erfunden, sondern als Fehler oder fehlend markiert.
- Wetter- und MQTT-Module sind programmiert und mit kontrollierten Testdaten geprüft. Im normalen Simulationsbetrieb senden sie **keine** Daten an externe Dienste.

Der Code wurde überprüft: **73 Python-Tests und 24 Untertests bestanden auf zwei Python-Versionen; zusätzlich 6 JavaScript-Logiktests.** Ein echter lokaler Programmstart, API-Aufrufe, das Stoppen und Neustarten sowie der Erhalt der simulierten Daten und Einstellungen wurden getestet. Das ist ein wichtiger Fortschritt, aber noch kein Test mit echten Sensoren am Raspberry Pi.

## Was ist noch nicht fertig?

- Die echten DHT22- und BME280-Sensoren müssen sicher angeschlossen und getestet werden. Laut Produktanzeige ist die bestellte Ampel ein GERUI-Modul (3,3–5 V; Rot/Gelb je 13 mA, Grün 25 mA). Die tatsächliche Pinbelegung und Polung sind noch nicht geklärt. Die Ampel darf wegen der angegebenen Ströme nicht direkt an Pi-GPIO-Pins angeschlossen werden; ein geeigneter Treiber ist vorgesehen. **Bitte noch nichts anschließen.**
- Zusätzlich ist ein ARCeli-Modul mit ENS160+AHT21 bestellt. Es liefert einen geschätzten eCO₂-Wert (keine direkte CO₂-Messung), Informationen zu flüchtigen organischen Verbindungen (TVOC) sowie Temperatur und Luftfeuchtigkeit. Es ist optional und noch nicht integriert oder an echter Hardware getestet.
- Die Webseite muss noch in echten Browsern auf dem Handy und PC getestet werden. Bisher waren die Browser-Tests durch einen fehlenden Browser blockiert; funktionierende Programmlogik beweist noch nicht, dass die Darstellung auf jedem Gerät passt.
- Der Pi muss noch ohne Bildschirm im Dauerbetrieb getestet werden, einschließlich Neustart, Zugriff im lokalen Netzwerk und Wartung über SSH.
- Gruppe **04** ist bestätigt. Die genaue MQTT-Serveradresse und der Topic-Präfix der Schule fehlen noch. Deshalb senden wir noch keine echten Daten an den Schulserver.
- Die fertige Installation, eine reale Vorführung und die Abgabe samt KI-Dokumentation stehen noch aus.

## Welches Betriebssystem verwenden wir?

Unser bisheriger Pi hat bereits **Raspberry Pi OS 64 Bit (Debian 13 Trixie)**. Wir behalten dieses System und stellen den Betrieb ohne Bildschirm später kontrolliert um. Für einen frisch eingerichteten zweiten Pi empfehlen wir **Raspberry Pi OS Lite 64 Bit**, da für die Webseite keine lokale Desktop-Oberfläche nötig ist.

Du brauchst keine Kopie unseres gesamten Raspberry-Pi-Datenträgers und keine fremden Passwörter. Du bekommst den Projektcode aus GitHub und eine einfache Anleitung mit einem Setup-Skript, das die benötigten Projektbestandteile installiert. So kannst du deinen eigenen Pi mit deinem eigenen Benutzerkonto sicher verwenden. Der aktuelle Stand ist noch der Simulationsprototyp. Die Installations- und Startskripte wurden im Cloud-Testsystem geprüft; die Installation auf einem echten zweiten Raspberry Pi steht noch aus.

## Wie kannst du einsteigen?

**GitHub:** [ClassPi – gemeinsamer Projektordner](https://github.com/YumiRDF/Classpi). Der vollständige, im Simulationsbetrieb geprüfte Prototyp und die Setup-Skripte werden in Kürze dort freigegeben. Warte bitte auf unsere Bestätigung, bevor du mit der Installation beginnst.

Die ausführliche technische Erklärung befindet sich im Projekt unter `docs/technical-guide.md`. Sie beschreibt die Sensoren, die Datenbank, die Lüftungsregeln, die Webseite und die Netzwerkverbindungen. Die [deutschsprachige Schritt-für-Schritt-Installationsanleitung](installation-de.md) erklärt den kurzen Vier-Befehle-Start und alle Vorbereitungsschritte. Die Skripte sind geprüft, der echte Pi-Installationslauf steht aber noch aus; bitte erst nach Freigabe ausführen.

Nächste Schritte: den zweiten Pi einrichten, den Simulationsbetrieb nach Anleitung ausprobieren, echte Hardware mit geprüfter Verkabelung testen, die Webseite am Handy/PC prüfen, Schulserver konfigurieren und die gemeinsame Präsentation vorbereiten.

Die KI hilft uns beim Programmieren, Testen und Dokumentieren. Wir entscheiden, was gebaut wird, führen die Arbeiten an der Hardware durch und müssen beide erklären können, wie das fertige System funktioniert.
