# ClassPi ohne Bildschirm: derselbe Link im lokalen Netz

**Gruppe 04 · 26. Dezember 2026 · Kazane → Kiwi / Ritsu · LAN-Check v1.0**

**Auf dem geprüften Pi lautet das Lesezeichen [http://raspberrypi.local:8080/](http://raspberrypi.local:8080/).** Es ist keine öffentliche Website. Der Pi und das Endgerät müssen im selben erreichbaren lokalen Netz sein. Ein anderer Pi mit anderem Hostnamen hat ein anderes Lesezeichen. Das ist das Messwert-Dashboard, **nicht** das private Entwickler-HQ.

## Was bereits funktioniert

| Am echten Gerät geprüft | Ergebnis |
|---|---|
| Dashboard vom Windows-PC über den Hostnamen und über die aktuelle lokale IPv4-Adresse abgerufen | Beide lieferten HTTP 200. Seitentitel über den Hostnamen: „ClassPi — Smart Classroom“. |
| Status über den Hostnamen: `GET /api/v1/status` | `mode: mock`. Die Daten sind simuliert; der Test bestätigt die Erreichbarkeit, keine physische Sensormessung. |
| Hostname und Avahi per separater, lesender SSH-Sitzung | Hostname `raspberrypi`; `avahi-daemon` aktiv und für den Start aktiviert. `classpi.local` wurde vom PC nicht aufgelöst. Keine Umbenennung erforderlich. |
| Automatischer Dashboardstart | **Nicht nachgewiesen.** Ein Python-Prozess lauschte auf einer einzelnen privaten IPv4-Adresse, Port 8080. Kein passender System- oder Benutzerdienst unter `*classpi*` / `*smart-classroom*` gefunden. Der dokumentierte Start läuft im Vordergrund. |
| iPhone, Schul-WLAN, Umzug zwischen Netzen und Start nach Neustart | **Noch nicht getestet.** Keine Netzwerk-/Diensteinstellung geändert, keine Sitzung beendet, kein Neustart ausgelöst. |

## So benutzt ihr den Link zu Hause oder in der Schule

1. Pi und Handy/PC mit dem **erlaubten** selben lokalen Netz verbinden. Das gespeicherte Lesezeichen im Browser öffnen. Die Schule muss die direkte Verbindung zwischen den Geräten erlauben.
2. Falls der Pi gerade neu verbunden wurde und der Name zwar aufgelöst wird, die Seite aber nicht lädt: Der Startbefehl bindet ClassPi **einmalig** an die beim Start gewählte IPv4-Adresse. Den alten Vordergrundprozess in dessen eigenem Terminal kontrolliert mit Strg+C beenden; nicht neben einem laufenden Prozess einen zweiten Sammler mit derselben Datenbank starten. Auf dem Pi im ausgecheckten Projekt `bash scripts/start-pi.sh --lan --dry-run` prüfen und dann `bash scripts/start-pi.sh --lan` starten. Ein laufender Prozess wechselt seine Bindung nicht automatisch.
3. Ohne Namensauflösung die aktuelle, im Terminal angezeigte **ClassPi URL** probieren. Funktioniert nur diese, liegt es wahrscheinlich am lokalen Namensdienst, einer Namenskollision oder gesperrtem Multicast. Funktioniert keine der beiden, zuerst Prozess, WLAN, richtiges Netz und Peer-Zugriff prüfen. Ein Gastnetz kann zwei Geräte trotz gleichem WLAN-Namen trennen.
4. Bei einer Sperre die Schul-IT nach einem zulässigen Klassenzimmer-/Labor-Netz fragen. Keine Firewall umgehen, keine Portfreigaben oder öffentlichen Tunnel einrichten. HTTP ist unverschlüsselt; keine Zugangsdaten über diese Verbindung senden.

**Lesende Diagnose** auf dem Pi: `hostnamectl --static`, `systemctl is-active avahi-daemon`, `systemctl is-enabled avahi-daemon`, `ss -ltn 'sport = :8080'`. Auf einem Windows-PC: `curl.exe --noproxy "*" -4 --max-time 8 -fsS http://raspberrypi.local:8080/api/v1/status`. Die aktuelle IP, Schulnetzdaten und Zugänge nicht in die öffentliche Dokumentation kopieren.

**Warum das funktioniert:** Avahi veröffentlicht den Gerätenamen per Multicast DNS im lokalen Netz. Dadurch muss das Lesezeichen keine feste DHCP-Adresse enthalten. mDNS startet aber nicht die App, überbrückt keine getrennten Netze und garantiert keinen eindeutigen Namen, falls mehrere gleichnamige Pis vorhanden sind. Einen eindeutigen Namen erst bei einer tatsächlichen Kollision gemeinsam festlegen.

## English: service handoff (proposal, not deployed)

Keep the verified hostname. The present launcher in [scripts/start-pi.sh](../../scripts/start-pi.sh) explicitly selects a single private IPv4 address and runs in the foreground. An HDMI monitor is not required for SSH; disconnecting HDMI alone is not the same as stopping or powering off the Pi. An approved service cutover is still needed before claiming unattended cold boot.

**Proposed configuration for independent Ritsu review:**

- Build on the existing [hardened system unit](../../deploy/smart-classroom.service) and [release layout](../../deploy/README.md), **not** a second user service. Keep the unprivileged service account, private persistent state, mock-only device restrictions, blank admin token, no published internet ports. The stock template listens on loopback; installing it alone does **not** supply this LAN URL. No need to enable user lingering.
- Prepare the root-owned immutable release, locked venv and private state directory. Keep home and school NetworkManager connection-profile identifiers in local configuration **only**, after the relevant network is approved. A proposed start adapter should bind one locally assigned private IPv4 for an approved active Ethernet/Wi-Fi profile. With an unknown profile, multiple candidates or missing address, default to local-only operation so the collector can continue, not a wildcard LAN listener. A private IP alone is not authorization. Do not fetch dependencies during startup.
- Arrange startup after network readiness. Readiness is a boot milestone, **not** a roaming trigger: add a reviewed profile/IP-change hook that compares the effective binding before restarting the single system service; debounce duplicate events and ignore unrelated interfaces. Use the same state dir and stop cleanly. Test recovery from missing Wi-Fi, rejection of unapproved LANs, and new DHCP leases before enabling unattended roaming. No such adapter or hook has been installed.
- Before a planned cutover, preserve an SQLite online backup and verify a separately restored copy, inventory the present process and exact state directory, and agree on a rollback window. No `killall`, no automatic reboot. Stop only the known foreground process via its controlling terminal after agreement. Import/verify the backed-up mock history once if the service uses a new state directory; do not copy a live SQLite main file alone or run two writers. This avoids silently making the dashboard appear empty.
- With reviewed files installed and the foreground service stopped: `sudo systemctl daemon-reload`; `sudo systemctl start smart-classroom.service`; `systemctl is-active smart-classroom.service`; verify the status endpoint from another permitted device and retained history. Only then `sudo systemctl enable smart-classroom.service`. Enabling is not proof of boot. Test one owner-authorized cold boot without a desktop login and one actual school-network transition. Pass = one collector, mock/read-only controls, prior and new samples, and the same bookmark reaching the correct project from phone/PC. No real sensors, external MQTT or system-wide exposure implied.
- **Rollback:** `sudo systemctl disable --now smart-classroom.service`; disable/remove only the newly installed transition hook and reviewed unit changes; `sudo systemctl daemon-reload`. Check port 8080 is free and the service has stopped. Re-run the known foreground command from the original checkout and private state, verify retained history and the bookmark. Preserve service-era data separately; do not overwrite the original with a stale backup. Restore the original network/Avahi configuration only if it was deliberately changed; none changed in this check.

**References:** [Raspberry Pi: local hostname and remote access](https://www.raspberrypi.com/documentation/computers/remote-access.html), [systemd service semantics (Debian Trixie)](https://manpages.debian.org/trixie/systemd/systemd.service.5.en.html), [previous Pi mock installation evidence](2026-12-25-pi-mock-install.md).
