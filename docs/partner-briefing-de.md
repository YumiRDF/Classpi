# ClassPi – Projektstand für unseren Teampartner

**Stand: 25. Dezember 2026 · Gruppe 04 · Marktplatz: 29. Januar 2027**

Hi! Hier ist der aktuelle Stand unseres Smart-Classroom-Projekts, damit du schnell einsteigen kannst.

**Wer macht was?** Unsere [aktuelle deutschsprachige Teamübersicht](team-rundown-de.md) erklärt alle Stationen, Aufgaben und wie du über Kiwi mithelfen kannst. Sie folgt den versionierten Rollen-Dateien, nicht einem angeblichen Live-Arbeitsstatus.

## Was bauen wir?

Unser Raspberry Pi 4 soll das Raumklima überwachen. DHT22 und BME280 liefern unabhängig voneinander Temperatur und Luftfeuchtigkeit; der BME280 zusätzlich den Luftdruck. Auf einer Webseite am Handy oder PC sollen Messwerte, Diagramme und Lüftungsempfehlung sichtbar sein. Die LED-Ampel soll die Empfehlung anzeigen. Wetterinformationen und die Übertragung der rohen Messwerte an den Schulserver gehören ebenfalls dazu.

## Was funktioniert schon?

**Der Software-Prototyp wurde jetzt auf unserem echten Raspberry Pi installiert und gestartet – im Simulationsmodus.**

- Der geprüfte Projektcode wurde direkt aus dem öffentlichen GitHub-Repository geladen. Das Installationsskript installierte die festgelegten Python-Abhängigkeiten; kein Betriebssystem wurde neu installiert oder aktualisiert.
- Ein Windows-PC hat die Webseite über das lokale Netzwerk erreicht. In Chrome haben wir die Übersicht mit dem klaren MOCK-Hinweis, zwei getrennten simulierten Sensoren, Diagramm und Statusanzeigen sowie die Historie mit Statistik und die schreibgeschützten Einstellungen gesehen.
- Die gespeicherten **simulierten** Werte blieben beim Stoppen und Neustarten des Programms erhalten; neue Werte kamen hinzu.
- Zuvor bestanden im Cloud-Testsystem 73 Python-Tests plus 24 Untertests auf zwei Python-Versionen und 6 JavaScript-Logiktests.

Das bedeutet: Webseite, Datenbank und Software laufen bereits zusammen auf einem echten Pi. **Die angezeigten Messwerte und LED-Befehle sind noch simuliert.** Es wurden keine echten Temperaturen gemessen und keine physische Lampe geschaltet.

## Was ist noch zu tun?

- Die echten DHT22- und BME280-Sensoren müssen sicher angeschlossen und geprüft werden. Die GERUI-Ampel darf nicht direkt an GPIO-Pins angeschlossen werden; genaue Pinbelegung, Polung und separater Treiber werden noch geprüft. **Bitte noch nichts anschließen.**
- Zusätzlich ist ein ARCeli-Modul mit ENS160+AHT21 vorgesehen. Es liefert geschätztes eCO₂ (keine direkte CO₂-Messung), TVOC sowie Temperatur und Luftfeuchtigkeit. Es ist optional und noch nicht integriert oder an echter Hardware getestet.
- Wir müssen die Handyansicht noch tatsächlich testen. Der Desktop-Browser-Test ist bestanden; eine vollständige Browserprüfung und Nutzung im Schulnetz stehen aus.
- Der Pi soll später ohne Bildschirm automatisch starten. Dauerbetrieb, systemd, Neustart des gesamten Pi und Wartung der installierten Dienstversion sind noch nicht getestet.
- Gruppe **04** ist bestätigt; die Serverdetails/der genaue Topic-Präfix der Schule und Wetterkonfiguration fehlen. Noch keine echten Wetter- oder MQTT-Daten abgerufen/gesendet.
- Dein frisch eingerichteter Pi ist separat zu testen. Auch die Präsentation und endgültige Abgabe stehen noch aus.

## Welches Betriebssystem verwenden wir?

Unser Pi hat Raspberry Pi OS 64 Bit (Debian 13 Trixie). Dieses System behalten wir. Auf einem neuen Pi empfehlen wir Raspberry Pi OS Lite 64 Bit (Trixie), ohne Desktop-Oberfläche. Der getestete bisherige Pi hat noch seine grafische Boot-Konfiguration; echte Headless-Verifikation steht aus.

## Wie kannst du einsteigen?

**GitHub:** [ClassPi – Projektcode und Dokumentation](https://github.com/YumiRDF/Classpi). Der bisherige geprüfte MOCK-Prototyp ist öffentlich verfügbar. Die [deutschsprachige Installationsanleitung](installation-de.md) beschreibt eine neue, einfachere Einrichtung mit einem kopierbaren Befehl für einen neuen Pi. Dafür braucht ihr die für genau diesen Pi ausdrücklich freigegebene Git-Version (40 Zeichen). Der neue Ein-Befehl-Start ist noch nicht auf einem echten ARM64-Pi verifiziert. Euren vorhandenen Pi oder Datenordner nicht ohne getrennte Prüfung und Freigabe aktualisieren oder ersetzen.

Du brauchst keine Kopie unseres Datenträgers und keine fremden Passwörter. Mit GitHub-Quellcode und Skripten richtest du ClassPi unter deinem eigenen Konto ein. Der bisherige alte MOCK-Stand wurde auf unserem bestehenden Pi geprüft. Die neue vereinfachte Einrichtung auf einem echten ARM64-Pi und dein eigener Pi mit frischer Lite-Installation sind noch getrennte Tests. Die [technische Erklärung](technical-guide.md) hilft dir zu verstehen, wie Sensoren, Datenbank, Lüftungsregeln, Webseite und Netzwerk zusammenarbeiten.

Wir richten deinen Simulationsbetrieb gemeinsam ein, klären dann die sichere Hardware-Verkabelung und arbeiten die echten Mess- und Netzwerktests ab. Für 3D-Druck bist du als Teampartner vorgesehen: Kiwi koordiniert Aufträge mit geprüftem Modell, Druckerprofil, Filament und Freigabe der Passformprüfung; Ritsu prüft die tatsächlichen Nachweise. Elektrische Verkabelung bleibt beim Projektinhaber. Noch kein Druck- oder Zugangsnachweis. KI hilft uns beim Programmieren, Testen und Dokumentieren. Wir entscheiden, arbeiten an der Hardware und müssen beide erklären können, wie das System funktioniert.
