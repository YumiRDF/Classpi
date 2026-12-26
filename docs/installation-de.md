# ClassPi – Installation für deinen Raspberry Pi

**Stand: 25. Dezember 2026 · Auf unserem echten Raspberry Pi im MOCK-Modus installiert und gestartet · Frische Partner-Lite-Installation noch offen**

Du brauchst keinen Datenträger-Klon von unserem Pi. GitHub enthält den geprüften öffentlichen Projektcode und die Setup-Skripte. Du verwendest deinen eigenen Pi, dein eigenes Benutzerkonto und deine eigenen Zugangsdaten.

> **Wichtig:** Aktuell läuft ClassPi nur im **MOCK-Modus** mit simulierten Messwerten. Es steuert keine echten GPIO-Pins, sendet keine Daten an den Schulserver und installiert keinen automatischen Hintergrunddienst. Die Installation und der Start wurden auf unserem vorhandenen Pi erfolgreich geprüft, einschließlich Windows/Chrome-Desktopzugriff und erhaltener simulierten Historie. **Dein Pi mit frischer Lite-Installation wurde noch nicht unabhängig getestet.** Verwende nur den getesteten oder gemeinsam freigegebenen GitHub-Stand.

## Wenn dein Betriebssystem bereit ist: vier Schritte mit Pflichtprüfung

Vorausgesetzt Raspberry Pi OS Trixie 64 Bit läuft, Git ist vorhanden und dein Pi hängt im erlaubten privaten LAN: Lass dir **vor der Installation den vollständigen Git-Commit (40 Zeichen) für diesen Pi ausdrücklich freigeben**. Ein neuer öffentlicher Stand auf GitHub ist nicht automatisch für dein Gerät freigegeben. Öffne das Terminal und überprüfe zuerst den neu geklonten Quellcode:

```sh
git clone https://github.com/YumiRDF/Classpi.git &&
cd Classpi &&
git rev-parse HEAD
```

Vergleiche die vollständige Ausgabe mit dem genehmigten Commit. Wenn sie abweicht: anhalten. Nur in diesem neuen, sauberen Klon kannst du den ausdrücklich bestätigten und lokal vorhandenen Stand mit `git switch --detach VOLLSTAENDIGER_FREIGEGEBENER_SHA` auswählen (den Platzhalter durch die 40 Zeichen ersetzen); danach nochmals `git rev-parse HEAD` prüfen. Falls der Stand fehlt, abweicht oder der Ordner schon existiert, frage uns statt irgendetwas zu löschen, zu aktualisieren oder ungeprüft zu installieren.

Erst wenn der genehmigte und der ausgegebene Commit genau gleich sind, verwende Bash und ersetze den Platzhalter durch den vollständigen genehmigten Commit (40 kleingeschriebene Hexadezimalzeichen). Die Prüffunktion verlangt eine erfolgreiche Git-Prüfung, exakte Übereinstimmung und einen sauberen Projektordner, auch ohne unversionierte Dateien. Sie läuft vor der Installation und erneut vor dem Start. Bei STOPP oder Fehler anhalten:

```sh
APPROVED_SHA='VOLLSTAENDIGER_FREIGEGEBENER_SHA'
classpi_source_guard() {
  local expected="${APPROVED_SHA:-}" actual dirty
  if [[ "$expected" =~ ^[0-9a-f]{40}$ ]] &&
     actual=$(git rev-parse --verify HEAD) &&
     [[ "$actual" == "$expected" ]] &&
     dirty=$(git status --porcelain=v1 --untracked-files=all) &&
     [[ -z "$dirty" ]]; then
    return 0
  fi
  printf '%s\n' 'STOPP: freigegebener Quellstand nicht bestätigt oder Projektordner nicht sauber.' >&2
  return 1
}
classpi_source_guard && bash scripts/install-pi.sh &&
  classpi_source_guard && bash scripts/start-pi.sh --lan
```

Danach öffnest du die im Terminal angezeigte **ClassPi URL** im Browser auf deinem PC oder Handy im selben privaten Netzwerk. Mit **Strg+C** beendest du ClassPi. Möchtest du die Einrichtung vorab nur prüfen, definiere dieselbe Prüffunktion mit dem genehmigten SHA und verwende `classpi_source_guard && bash scripts/install-pi.sh --dry-run` (es wird nichts installiert). In einem neuen Terminal musst du die Funktion mit derselben Freigabe erneut definieren; bei fehlender Funktion oder STOPP nicht ohne Prüfung starten und keine Dateien zwangsweise bereinigen. Fehlen dir Betriebssystem, Git oder SSH, folge den ausführlichen Schritten unten.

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

## 4. ClassPi installieren

Definiere in Bash dieselbe Prüffunktion wie im Kurzstart; ersetze den Platzhalter durch den vollständigen ausdrücklich freigegebenen SHA. Führe erst dann eine reine Vorabprüfung aus. Sie zeigt an, ob dein Pi passt und was installiert werden soll, ohne das System zu ändern:

```sh
APPROVED_SHA='VOLLSTAENDIGER_FREIGEGEBENER_SHA'
classpi_source_guard() {
  local expected="${APPROVED_SHA:-}" actual dirty
  if [[ "$expected" =~ ^[0-9a-f]{40}$ ]] &&
     actual=$(git rev-parse --verify HEAD) &&
     [[ "$actual" == "$expected" ]] &&
     dirty=$(git status --porcelain=v1 --untracked-files=all) &&
     [[ -z "$dirty" ]]; then
    return 0
  fi
  printf '%s\n' 'STOPP: freigegebener Quellstand nicht bestätigt oder Projektordner nicht sauber.' >&2
  return 1
}
classpi_source_guard && bash scripts/install-pi.sh --dry-run
```

Nur wenn die Vorabprüfung erfolgreich ist, verwende im gleichen Terminal die Prüffunktion unmittelbar vor der Einrichtung erneut:

```sh
classpi_source_guard && bash scripts/install-pi.sh
```

Wenn du ein neues Terminal öffnest oder die Funktion fehlt, definiere sie mit dem genehmigten SHA erneut. Bei STOPP oder Fehler anhalten; keine Installation ohne die Funktion starten.

**Nicht** `sudo bash scripts/install-pi.sh` verwenden. Das Skript soll unter deinem normalen Benutzerkonto laufen. Nur wenn notwendige Grundpakete fehlen, kann es selbst sudo für genau diese Pakete anfordern.

Das Skript prüft, ob es wirklich auf einem Raspberry Pi mit Trixie/ARM64/System-Python 3.13 und einem sauberen Git-Projektordner läuft. Es verwendet die festgelegte offizielle ARM64-uv-Version 0.13.15, prüft den hinterlegten Hash eines Downloads und richtet nur die markierte projektbezogene Python-Umgebung ein. Es installiert die gesperrten Projektabhängigkeiten in seiner eigenen Python-Umgebung, ohne System-Python zu verändern, lädt keine anderen Python-Versionen nach und installiert keinen automatischen Dienst. Vorhandene fremde Python-Umgebungen und Daten werden nicht überschrieben. Du brauchst uv deshalb nicht vorher selbst zu installieren. Wenn die Prüfung fehlschlägt, bitte den Fehler melden; nicht durch Löschen, andere Downloads oder erzwungene Updates umgehen.

## 5. ClassPi starten

Beginne diesen Schritt nur, wenn die Quellstandprüfung und Installation in Schritt 4 erfolgreich abgeschlossen wurden. Verwende vor jeder Startvariante und auch vor der Start-Vorabprüfung dieselbe Prüffunktion. In einem neuen Terminal definiere sie wie in Schritt 4 erneut mit dem ausdrücklich freigegebenen SHA. Bei fehlender Funktion, STOPP oder Fehler nicht starten.

### Auf dem Pi selbst – nur lokal

```sh
classpi_source_guard && bash scripts/start-pi.sh
```

Das Skript startet die Anwendung im Vordergrund. Auf dem Pi selbst ist sie über `http://127.0.0.1:8080/` erreichbar. Achtung: Diese Adresse zeigt auf das jeweilige Gerät, deshalb funktioniert sie **nicht** vom anderen PC/Handy aus; auf Raspberry Pi OS Lite wird üblicherweise auch kein Browser am Pi benutzt.

### Am eigenen PC oder Handy – im erlaubten privaten Netzwerk

Verbinde Pi und PC/Handy mit demselben von dir autorisierten privaten WLAN/LAN. Prüfe den geplanten lokalen Netzwerkstart:

```sh
classpi_source_guard && bash scripts/start-pi.sh --lan --dry-run
```

Wenn die angezeigte Adresse zu deinem vorgesehenen privaten Netzwerk gehört, starte:

```sh
classpi_source_guard && bash scripts/start-pi.sh --lan
```

Das Terminal zeigt die **ClassPi URL** mit der tatsächlichen lokalen Adresse. Öffne genau diese angezeigte URL im Browser deines PCs oder Handys. Falls das Skript mehrere geeignete Adressen nennt, wähle nur die Adresse des richtigen privaten Netzwerks und führe den Start erneut mit `classpi_source_guard && bash scripts/start-pi.sh --lan DEINE-IP` aus. Ersetze `DEINE-IP` durch die entsprechende angezeigte Adresse.

Das Skript bindet die Webseite nur an eine gewählte geeignete private lokale Adresse. HTTP im WLAN ist nicht verschlüsselt: Dieser Simulationsbetrieb bleibt schreibgeschützt. **Keine Portweiterleitung, kein öffentlicher Server, keine Zugangsdaten im Browser.** Sind das Schul-/Gastnetz oder die Geräte voneinander abgeschottet, frage den Netzwerkadministrator oder uns. Umgehe die Netzwerksperre nicht.

## 6. Was du jetzt sehen solltest

Die Seite heißt ClassPi. Auf unserem Windows-PC hat Chrome die Übersicht mit getrennten simulierten DHT22-/BME280-Werten, Diagramm und Statusanzeigen sowie die Historie/Statistik und deaktivierte Einstellungen tatsächlich angezeigt. Auf deinem Gerät sollten dieselben Ansichten erscheinen. Sie muss deutlich als **MOCK/SIMULATED DATA** gekennzeichnet sein. Die virtuelle LED-Ampel entspricht der Empfehlung im Testbetrieb; es leuchtet dadurch keine echte Lampe. Wetter ist ohne passende Konfiguration nicht eingerichtet, MQTT ist deaktiviert, und Einstellungen sind in diesem Startskript schreibgeschützt. Nach ungefähr einer Minute werden weitere simulierte Messwerte erfasst; es kann am Anfang wenig Historie verfügbar sein.

Wenn die Seite nicht erreichbar ist oder der erwartete Hinweis fehlt, gib uns den Fehler durch. Wir prüfen das, bevor du mit Hardware arbeitest.

## 7. Stoppen und später erneut starten

Lass das Terminal geöffnet, solange du ClassPi verwendest. In der laufenden Terminalsitzung kannst du das Programm mit **Strg+C** beenden. Es ist noch kein automatisch startender Dauerbetrieb.

Beim nächsten Start (wieder im Projektordner `Classpi`) verwendest du denselben Befehl, beispielsweise `classpi_source_guard && bash scripts/start-pi.sh --lan`. Definiere die Prüffunktion in einem neuen Terminal nochmals mit dem genehmigten SHA wie in Schritt 4; bei STOPP nicht starten. Der reguläre Start benutzt eine private, gekennzeichnete Datendatei/State-Verzeichnissammlung im Projektordner und bewahrt die simulierte Historie zwischen Starts. Lösche den Datenordner nicht einfach, falls etwas nicht funktioniert. Starte nicht gleichzeitig zwei Instanzen mit demselben Datenordner.

## 8. Falls etwas nicht klappt

| Problem | Was du tun sollst |
|---|---|
| `git: command not found` | Führe die Grundpaket-Installation in Schritt 3 aus (nur nach Prüfung der Paketliste). |
| Betriebssystem, Architektur oder Python nicht unterstützt | Kopiere die Fehlermeldung. Installiere kein anderes Betriebssystem und aktualisiere Python nicht auf Verdacht. |
| Projektdateien oder Script fehlen | Prüfe, ob du den vollständigen geprüften GitHub-Stand und richtigen Projektordner hast. |
| Installer meldet fremde/beschädigte Python-Umgebung oder Prüfsummenfehler | Stoppe; keine Ordner löschen und keinen Ersatzdownload verwenden. Wir prüfen gemeinsam den Stand. |
| Port bereits belegt | Stoppe deine bisherige Instanz. Alternativ kannst du `classpi_source_guard && bash scripts/start-pi.sh --lan --port 8081` verwenden und dann die angezeigte URL öffnen. |
| Keine geeignete lokale Netzwerkadresse / mehrere Adressen | Prüfe dein erlaubtes privates LAN; bei mehreren Adressen wähle nur die richtige tatsächlich angezeigte Adresse. Keine Router-/Firewall-Änderung. |
| Seite zeigt keine Daten oder zeigt einen Fehler | Prüfe, ob das Terminal noch läuft, warte auf einen neuen Messzyklus und schicke uns eine bereinigte Fehlermeldung. Keine echten Sensoren anschließen, um einen Simulationsfehler zu „lösen“. |

Schicke uns bei Problemen den genauen Befehl und die Fehlermeldung (bitte Passwörter, Zugangsdaten, private Netzwerkinformationen oder persönliche Daten in Screenshots abdecken).

### Was bereits geprüft wurde und was noch offen ist

Am 25. Dezember 2026 wurde der öffentliche GitHub-Stand `addfe05b8054071399bdb188b19f40a9a333e1b2` auf unserem **echten Raspberry Pi** mit Raspberry Pi OS 64 Bit, Debian 13.8 Trixie, Python 3.13.5 installiert. Beide Vorabprüfungen und der eigentliche Start liefen erfolgreich. Die Grundpakete waren bereits vorhanden; die festgelegte ARM64-uv-Version 0.13.15 wurde nach Prüfsummenprüfung installiert und 19 gesperrte Produktionsabhängigkeiten in der privaten Projektumgebung eingerichtet. Es wurde kein Betriebssystem-Upgrade durchgeführt.

Ein Windows-PC hat die Webseite im lokalen Netzwerk erreicht. Chrome hat die simulierte Übersicht, Historie mit Statistik und die schreibgeschützten Einstellungen angezeigt. Die beiden virtuellen Sensoren lieferten getrennte Daten; Wetter war nicht eingerichtet, MQTT deaktiviert, LED-Befehle simuliert. Beim Stoppen und Neustarten blieben die Daten erhalten und die Anzahlen der zuvor vorhandenen Aufzeichnungen stiegen von 1/1 auf 2/2.

**Noch nicht geprüft:** dein frischer Raspberry Pi OS Lite, die APT-Grundpaket-Installation auf einem Gerät, Handyansicht/vollständige Browserprüfung, Schulnetz, echter Dauerbetrieb ohne Bildschirm, echte Sensoren/LED, Wetterabruf und Schul-MQTT. Dieser Test war auf unserem vorhandenen Pi und ausschließlich im MOCK-Modus. Verändere die Skripte oder Live-Modus-Sperre nicht auf eigene Faust. Die [genaue Testdokumentation](evidence/2026-12-25-pi-mock-install.md) hält die Ergebnisse und Grenzen fest.
