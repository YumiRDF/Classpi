# ClassPi – Installation für deinen Raspberry Pi

**Bisheriger Nachweis: 25. Dezember 2026 · Alter Stand addfe auf unserem Pi im MOCK-Modus gestartet · Neuer Ein-Befehl-Start und frische ARM64-/Partnerinstallation noch nicht vor Ort geprüft**

Du brauchst keinen Datenträger-Klon von unserem Pi. GitHub enthält den geprüften öffentlichen Projektcode und die Setup-Skripte. Du verwendest deinen eigenen Pi, dein eigenes Benutzerkonto und deine eigenen Zugangsdaten.

> **Wichtig:** Aktuell läuft ClassPi nur im **MOCK-Modus** mit simulierten Messwerten. Es steuert keine echten GPIO-Pins, sendet keine Daten an den Schulserver und installiert keinen automatischen Hintergrunddienst. Die bisherige Installation des alten Stands addfe auf unserem vorhandenen Pi wurde geprüft, einschließlich Windows/Chrome-Desktopzugriff und erhaltener simulierter Historie. **Die unten beschriebene neue Ein-Befehl-Einrichtung und der neue Startbefehl sind noch nicht auf einem echten ARM64-Pi verifiziert; auch dein Pi mit frischer Lite-Installation wurde noch nicht unabhängig getestet.** Verwende nur die für deinen Pi ausdrücklich freigegebene Git-Version.

## Schnellstart: ein Befehl für einen neuen Pi

Voraussetzung: Raspberry Pi OS Trixie 64 Bit, Git und ein erlaubtes privates
WLAN/LAN. Du bekommst vom Projektleiter die **freigegebene Version mit 40 Zeichen**.
Setze sie anstelle von VOLLSTAENDIGER_FREIGEGEBENER_SHA ein und kopiere den ganzen
Befehl ins Terminal (nur wenn der Ordner Classpi noch nicht existiert):

```bash
SHA='VOLLSTAENDIGER_FREIGEGEBENER_SHA'; [[ "$SHA" =~ ^[0-9a-f]{40}$ ]] && git clone --no-checkout https://github.com/YumiRDF/Classpi.git Classpi && cd Classpi && git switch --detach "$SHA" && actual="$(git rev-parse --verify HEAD)" && [[ "$actual" == "$SHA" ]] && dirty="$(git status --porcelain=v1 --untracked-files=all)" && [[ -z "$dirty" ]] && bash scripts/classpi.sh setup --approved-sha "$SHA" --lan
```

Öffne die angezeigte ClassPi URL auf deinem PC oder Handy im selben Netzwerk.
ClassPi prüft die freigegebene Version, installiert die benötigten Python-Pakete
und startet im Terminal. Es verwendet nur simulierte Daten. Drücke **Strg+C**,
um ClassPi zu stoppen. Später verwendest du im Classpi-Ordner:

```bash
~/.local/bin/classpi start --lan
~/.local/bin/classpi status
~/.local/bin/classpi stop
```

Die letzten zwei Befehle kannst du in einem zweiten Terminal verwenden. `start`
ohne `--lan` erlaubt Zugriff nur am Pi. Die freigegebene Version wird lokal
gespeichert; keine Prüffunktion und keine erneute Eingabe nötig. Es gibt keine
automatische Aktualisierung, kein sudo und keinen automatischen Start beim Booten.
Bei einem vorhandenen Ordner, einer Fehlermeldung oder nicht freigegebener
Version: nichts löschen, sondern den Projektleiter fragen.

Der am vorhandenen Pi im MOCK-Modus beobachtete frühere Stand hat den Commit `addfe05b8054071399bdb188b19f40a9a333e1b2`. Er ist ein datierter Nachweis, keine automatische Freigabe für eine neue Installation. Auch neuere geprüfte Softwarestände belegen nicht, dass sie bereits auf einem Pi laufen; siehe [Wartungskurzcheck](pi-session-preflight-de.md).

**Aktueller Offline-Test (26.12.2026):** Auf einem x86-64-Rechner wurde der exakte öffentliche Quellinhalt `208651da26b5f0683f3db3dd86da65402811a5bb` abgeglichen; das eigentliche Git-Commit-Objekt war dort nicht vorhanden. In getrennten leeren Testumgebungen bestand nur die Offline-Prüfung der festgelegten Abhängigkeiten mit uv 0.13.15 und Python 3.12.16/3.13.5. Ein vollständiger genehmigter lokaler Paketsatz fehlte, deshalb wurden die frische Installation mit `uv sync`, der Paketimport sowie Mock-Start/Neustart **nicht ausgeführt (BLOCKIERT)**. Kein Download oder Cache-Umweg. Das ist weder ein nachgewiesener frischer Git-Klon noch eine erfolgreiche ARM64-/Pi- oder Partnerinstallation.

## 1. Raspberry Pi vorbereiten (nur falls nötig)

Du brauchst:

- Raspberry Pi 4 mit passendem Netzteil und microSD-Karte.
- Raspberry Pi OS **64 Bit**, Debian **Trixie**, mit System-Python **3.13**.
- Internetzugang für die erste Installation und ein erlaubtes privates lokales Netzwerk, wenn du später die Webseite am PC/Handy öffnen willst.

Falls schon Raspberry Pi OS auf deinem Pi läuft, installiere nicht einfach ein neues Betriebssystem. Wir prüfen zuerst, ob dein System passt. Falls du einen neuen leeren Datenträger einrichten willst:

1. Lade den [offiziellen Raspberry Pi Imager](https://www.raspberrypi.com/software/) auf deinen PC.
2. Wähle Raspberry Pi 4 und **Raspberry Pi OS Lite (64-bit)**. Achte darauf, dass du die benötigte Trixie-Version wählst. Lite reicht, weil unser Programm eine Webseite bereitstellt und keine Desktop-Oberfläche am Pi benötigt.
3. Konfiguriere, soweit angeboten, deinen eigenen Benutzernamen, ein eigenes Passwort und bei Bedarf dein privates WLAN und SSH. Kopiere keine Zugangsdaten von unserem Pi.
4. Wähle nur die richtige, leere microSD-Karte. **Der Schreibvorgang löscht den Inhalt der ausgewählten Karte.** Sichere vorhandene Daten vorher und fahre nicht fort, wenn du dir beim Datenträger unsicher bist.
5. Lege die fertig vorbereitete Karte in deinen Pi, schalte ihn ein und verbinde ihn mit deinem Netzwerk.

Schließe noch keine Sensoren oder die LED-Ampel an. Die genaue Verkabelung wird separat freigegeben.

## 2. Terminal öffnen

Du kannst am Pi selbst ein Terminal verwenden (mit Bildschirm/Tastatur) oder dich von deinem PC per SSH in deinem eigenen lokalen Netzwerk verbinden. Bei Windows kannst du dafür PowerShell öffnen.

Wenn SSH auf deinem Pi eingerichtet ist, lautet das Schema:

```sh
ssh BENUTZER@PI-ADRESSE
```

Ersetze `BENUTZER` durch deinen eigenen Pi-Benutzernamen und `PI-ADRESSE` durch den tatsächlichen lokalen Hostnamen bzw. die lokale IP-Adresse deines Pi (z. B. aus deinem Router oder vom Pi selbst). Kopiere die Platzhalter nicht unverändert. Verwende ausschließlich dein eigenes autorisiertes Gerät/Konto. Beim Passwort werden beim Tippen eventuell keine Zeichen angezeigt; das ist normal. Gib uns dein Passwort nicht weiter.

Alles ab hier führst du **im Terminal auf dem Raspberry Pi** aus (auch wenn dieses Terminal per SSH auf deinem PC angezeigt wird). Kopiere die Befehle zeilenweise.

## 3. Projekt herunterladen

Den geprüften öffentlichen Simulationsprototyp findest du hier:

[ClassPi auf GitHub](https://github.com/YumiRDF/Classpi)

Prüfe zunächst, ob Git vorhanden ist:

```sh
git --version
```

Falls die Grundpakete Git, curl oder CA-Zertifikate fehlen, prüfe zuerst, was installiert würde:

```sh
sudo apt-get update
apt-get -s install --no-install-recommends --no-upgrade --no-remove git curl ca-certificates
```

Die zweite Zeile simuliert den Installationsplan. Schau, ob **0 vorhandene Pakete aktualisiert und 0 entfernt** werden. Falls der Plan Änderungen an vorhandenen Paketen verlangt oder du dir unsicher bist, halte an und frage uns. Nur wenn die Prüfung passt, installiere die fehlenden Grundpakete:

```sh
sudo apt-get install --no-install-recommends --no-upgrade --no-remove git curl ca-certificates
```

Dein Pi kann nach deinem eigenen sudo-Passwort fragen. Wir führen kein vollständiges Systemupgrade durch. Sind alle drei Pakete schon vorhanden, überspringe diesen Schritt.

Lade danach den Projektcode in einen neuen Ordner herunter, wechsle in den Projektordner und prüfe den vollständigen Quellstand:

```sh
git clone https://github.com/YumiRDF/Classpi.git &&
cd Classpi &&
git rev-parse HEAD
```

Vergleiche die Ausgabe mit dem vollständigen, ausdrücklich genehmigten Git-Commit für diese Installation. Wähle einen abweichenden Stand nur im neuen sauberen Klon und nur wie im Kurzstart beschrieben aus; prüfe ihn danach erneut. **Ohne genaue Übereinstimmung nicht mit Schritt 4 beginnen.** Falls der Ordner schon existiert, lösche ihn nicht. Frage nach, ob du bereits den richtigen Stand hast. Der Installer schützt bereits vorhandene, nicht von ihm erzeugte Umgebungen. Wir möchten keine vorhandenen Dateien oder Daten unbemerkt überschreiben.

## 4. ClassPi installieren und starten

Verwende den Schnellstart oben. Wenn du bereits im **geprüften**, freigegebenen
Classpi-Ordner bist, genügt dieser Befehl mit der vollständigen freigegebenen
Version:

```bash
SHA='VOLLSTAENDIGER_FREIGEGEBENER_SHA'; [[ "$SHA" =~ ^[0-9a-f]{40}$ ]] && actual="$(git rev-parse --verify HEAD)" && [[ "$actual" == "$SHA" ]] && dirty="$(git status --porcelain=v1 --untracked-files=all)" && [[ -z "$dirty" ]] && bash scripts/classpi.sh setup --approved-sha "$SHA" --lan
```

Mit `--dry-run` am Ende wird in einem bereits korrekt heruntergeladenen und geprüften Projektordner nur geprüft, nicht installiert oder gestartet. Der erste Git-Download legt den Projektordner an.
Fehlende Systempakete werden angezeigt; ClassPi fordert kein sudo-Passwort an.
Wenn die Installation fehlschlägt, bleiben vorhandene Daten erhalten. Eine
unbekannte oder veränderte Installation wird nicht überschrieben.

## 5. ClassPi später starten

```bash
~/.local/bin/classpi start --lan
```

Ohne `--lan` ist ClassPi nur am Pi erreichbar. Wenn mehrere passende Netzwerke
angezeigt werden, wähle mit `--lan DEINE-IP` ausdrücklich die passende Adresse.
Die angezeigte URL öffnest du am PC oder Handy im selben erlaubten Netzwerk.
Mit `--dry-run` wird nur geprüft.

## 6. Was du jetzt sehen solltest

Die Seite heißt ClassPi. Auf unserem Windows-PC hat Chrome die Übersicht mit getrennten simulierten DHT22-/BME280-Werten, Diagramm und Statusanzeigen sowie die Historie/Statistik und deaktivierte Einstellungen tatsächlich angezeigt. Auf deinem Gerät sollten dieselben Ansichten erscheinen. Sie muss deutlich als **MOCK/SIMULATED DATA** gekennzeichnet sein. Die virtuelle LED-Ampel entspricht der Empfehlung im Testbetrieb; es leuchtet dadurch keine echte Lampe. Wetter ist ohne passende Konfiguration nicht eingerichtet, MQTT ist deaktiviert, und Einstellungen sind in diesem Startskript schreibgeschützt. Nach ungefähr einer Minute werden weitere simulierte Messwerte erfasst; es kann am Anfang wenig Historie verfügbar sein.

Wenn die Seite nicht erreichbar ist oder der erwartete Hinweis fehlt, gib uns den Fehler durch. Wir prüfen das, bevor du mit Hardware arbeitest.

## 7. Stoppen und später erneut starten

Lass das Terminal geöffnet, solange du ClassPi verwendest. In der laufenden Terminalsitzung kannst du das Programm mit **Strg+C** beenden. Es ist noch kein automatisch startender Dauerbetrieb.

Beim nächsten Start im Classpi-Ordner genügt `~/.local/bin/classpi start --lan`.
Status prüfen: `~/.local/bin/classpi status`. Stoppen: Strg+C im Startterminal,
oder `~/.local/bin/classpi stop` in einem zweiten Terminal. Das Stoppen gilt
nur für einen mit diesem neuen Wrapper gestarteten Prozess. Der Datenordner und
seine simulierte Historie bleiben erhalten. Starte keine zweite Instanz mit
demselben Datenordner. Aktualisierungen erfolgen separat nach Prüfung und Sicherung.

## 8. Falls etwas nicht klappt

| Problem | Was du tun sollst |
|---|---|
| `git: command not found` | Führe die Grundpaket-Installation in Schritt 3 aus (nur nach Prüfung der Paketliste). |
| Betriebssystem, Architektur oder Python nicht unterstützt | Kopiere die Fehlermeldung. Installiere kein anderes Betriebssystem und aktualisiere Python nicht auf Verdacht. |
| Projektdateien oder Script fehlen | Prüfe, ob du den vollständigen geprüften GitHub-Stand und richtigen Projektordner hast. |
| Installer meldet fremde/beschädigte Python-Umgebung oder Prüfsummenfehler | Stoppe; keine Ordner löschen und keinen Ersatzdownload verwenden. Wir prüfen gemeinsam den Stand. |
| Port bereits belegt | Stoppe deine bisherige Instanz. Starte erneut erst, wenn der bisherige Server beendet ist. |
| Keine geeignete lokale Netzwerkadresse / mehrere Adressen | Prüfe dein erlaubtes privates LAN; bei mehreren Adressen wähle nur die richtige tatsächlich angezeigte Adresse. Keine Router-/Firewall-Änderung. |
| Seite zeigt keine Daten oder zeigt einen Fehler | Prüfe, ob das Terminal noch läuft, warte auf einen neuen Messzyklus und schicke uns eine bereinigte Fehlermeldung. Keine echten Sensoren anschließen, um einen Simulationsfehler zu „lösen“. |

Schicke uns bei Problemen den genauen Befehl und die Fehlermeldung (bitte Passwörter, Zugangsdaten, private Netzwerkinformationen oder persönliche Daten in Screenshots abdecken).

### Was bereits geprüft wurde und was noch offen ist

Am 25. Dezember 2026 wurde der öffentliche GitHub-Stand `addfe05b8054071399bdb188b19f40a9a333e1b2` auf unserem **echten Raspberry Pi** mit Raspberry Pi OS 64 Bit, Debian 13.8 Trixie, Python 3.13.5 installiert. Beide Vorabprüfungen und der eigentliche Start liefen erfolgreich. Die Grundpakete waren bereits vorhanden; die festgelegte ARM64-uv-Version 0.13.15 wurde nach Prüfsummenprüfung installiert und 19 gesperrte Produktionsabhängigkeiten in der privaten Projektumgebung eingerichtet. Es wurde kein Betriebssystem-Upgrade durchgeführt.

Ein Windows-PC hat die Webseite im lokalen Netzwerk erreicht. Chrome hat die simulierte Übersicht, Historie mit Statistik und die schreibgeschützten Einstellungen angezeigt. Die beiden virtuellen Sensoren lieferten getrennte Daten; Wetter war nicht eingerichtet, MQTT deaktiviert, LED-Befehle simuliert. Beim Stoppen und Neustarten blieben die Daten erhalten und die Anzahlen der zuvor vorhandenen Aufzeichnungen stiegen von 1/1 auf 2/2.

**Noch nicht geprüft:** dein frischer Raspberry Pi OS Lite, die APT-Grundpaket-Installation auf einem Gerät, Handyansicht/vollständige Browserprüfung, Schulnetz, echter Dauerbetrieb ohne Bildschirm, echte Sensoren/LED, Wetterabruf und Schul-MQTT. Dieser Test war auf unserem vorhandenen Pi und ausschließlich im MOCK-Modus. Verändere die Skripte oder Live-Modus-Sperre nicht auf eigene Faust. Die [genaue Testdokumentation](evidence/2026-12-25-pi-mock-install.md) hält die Ergebnisse und Grenzen fest.
