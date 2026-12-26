# ClassPi – unser Team und die Aufgabenstationen

**Rollenstand: v1.13.0 · Gruppe 04**

Diese Übersicht hilft dir, dich im Projekt zurechtzufinden. Die Namen stehen für tatsächlich registrierte KI-Arbeitsrollen mit klaren Zuständigkeiten. Das ist keine Echtzeitanzeige, keine Aussage, dass alle gleichzeitig arbeiten, und kein Nachweis fertiger Funktionen. Die Anleitungen und Zuständigkeiten sind in Git versioniert.

## Wer kümmert sich worum?

<!-- BEGIN GENERATED ROSTER -->
| Station / Kennung | Zuständigkeit (Deutsch) | Berichtet an | Rollenfassung |
|---|---|---|---|
| **Kiwi** (`kiwi`) | **Projektkoordination:** Übersetzt unsere Projektideen in konkrete Aufgaben für die Fachrollen, fragt nur bei wichtigen fehlenden Angaben nach, koordiniert und prüft Ergebnisse. Kiwi ist unser Ansprechpartner, nicht Ersatz für die Fachrollen. | Projektleitung (Mensch) | [Overseer · v1.12.0](../agents/overseer.md) |
| **Hotaru** (`hotaru`) | **Elektronik und Sensoren:** Prüft die tatsächlichen Bauteile, Messsensoren, sichere Verkabelung und LED-Ampel. Pflegt die Teileliste: vorhanden, bestellt, noch nötig oder optional. Wir Menschen verdrahten erst nach Freigabe. | Kiwi | [Hardware & Sensors · v1.12.0](../agents/hardware.md) |
| **Shigure** (`shigure`) | **Daten und Programm auf dem Pi:** Sammelt getrennte Messwerte, speichert sie in SQLite, berechnet Statistiken und Lüftungsempfehlungen. Liefert eine einheitliche Datenschnittstelle für die Webseite. | Kiwi | [Data & Backend · v1.12.0](../agents/data-backend.md) |
| **Kohaku** (`kohaku`) | **Webseite und Bedienbarkeit:** Gestaltet unsere Messwert-Webseite für Handy und PC: Karten, Diagramme, verständliche Warnungen und Einstellungen. Das interne Entwickler-HQ ist separat. | Kiwi | [Dashboard & UX · v1.12.0](../agents/dashboard.md) |
| **Kazane** (`kazane`) | **Wetter, Schulserver und Netzwerk:** Verbindet (nach Freigabe) Wetterdaten und die Schul-MQTT-Schnittstelle mit ClassPi. Prüft lokale Erreichbarkeit und dass Ausfälle die Messung nicht stoppen. | Kiwi | [Integrations · v1.12.0](../agents/integrations.md) |
| **Ritsu** (`ritsu`) | **Installation und Qualitätsprüfung:** Prüft unabhängige Tests, Installation auf dem Pi, Datensicherung, Neustart und sichere Rückkehr zum vorherigen Stand. Eine Simulation ist kein Hardware-Test. | Kiwi | [DevOps & QA · v1.12.0](../agents/devops-qa.md) |
| **Koyori** (`koyori`) | **Anforderungen, Dokumentation und Abgabe:** Vergleicht Arbeitsfortschritt mit der Schulaufgabe, pflegt Nachweise, Anleitungen, Teamübersicht und Vorbereitung unserer Präsentation. KI-Nutzung bleibt dokumentiert. | Kiwi | [Requirements & Delivery · v1.12.0](../agents/requirements-delivery.md) |
| **Takumi** (`takumi`) | **Gehäuse und 3D-Konstruktion:** Entwirft editierbare Modelle, Halterungen, Luftführung und Zugänglichkeit. Maße, Passform, Druck und Kühlung werden separat geprüft. Der Teampartner übernimmt nach Freigabe den 3D-Druck; Kiwi koordiniert. | Kiwi | [Mechanical & 3D Design · v1.2.0](../agents/mechanical.md) |
| **Chihaya** (`ritsu-chihaya`) | **Unabhängige Browser-Prüfung:** Unterstützt Ritsu bei ausdrücklich zugewiesenen Browser-Tests. Eine nicht verfügbare Testumgebung wird als Hindernis dokumentiert, nicht als bestandener Test. | Ritsu | [Independent browser QA reviewer · v1.0.2](../agents/subagents/ritsu/chihaya.md) |
| **Fuyune** (`fuyune`) | **Figuren und wiederverwendbare Grafikdateien:** Erstellt im Auftrag von Kohaku/Kiwi freigegebene Figuren- und Grafikelemente für das interne Entwickler-HQ, etwa Takumis Darstellung. Kein eigenständiges Veröffentlichen. | Kohaku | [Character & production asset artist · v1.2.0](../agents/subagents/kohaku/fuyune.md) |
| **Suzune** (`suzune`) | **Raum-Grafikkonzepte:** Entwirft im Rahmen zugewiesener Konzeptarbeit Räume aus der Draufsicht, mit passenden Wegen, Möbeln und Zugängen. Kein selbstständiger Umbau des Dashboards. | Kohaku | [Room concept artist · v1.1.0](../agents/subagents/kohaku/suzune.md) |
<!-- END GENERATED ROSTER -->

Die Rollenliste umfasst 11 registrierte Teammitglieder (Kiwi, 7 Fachleitungen und 3 zugeordnete Assistenzrollen). Das sind keine gleichzeitigen Arbeitsplätze oder laufenden Aufgaben.

## Geplante Plätze sind keine zusätzlichen Teammitglieder

Die folgenden Namen sind Ideen für mögliche spätere Verstärkung. Sie sind **nicht rekrutiert** und können nicht angesprochen oder mit Aufgaben beauftragt werden. Erst ein tatsächlich eingerichteter, geprüfter Arbeitsauftrag und die Registrierung würden das ändern.

<!-- BEGIN GENERATED PLANNED SEATS -->
- Hotaru: Mikage, Kagari, Ibuki.
- Shigure: Towa, Natsume, Isuzu.
- Kohaku: Rikka, Kureha, Miyori.
- Kazane: Shizuku, Tsugumi, Mitsuba.
- Ritsu: Hibari, Isana.
- Koyori: Tsuzuri, Kiyose, Mihane.
- Takumi: Tobari, Sazanka, Kohane.
<!-- END GENERATED PLANNED SEATS -->

## So arbeiten die Stationen zusammen

- **Von der Elektronik zur Webseite:** Hotaru beschreibt geprüfte Sensoren und Messwertformate. Shigure nimmt die Daten auf, Kohaku zeigt sie an. Wenn eine Schnittstelle geändert werden soll, prüfen die betroffenen Rollen die Änderung und bestätigen sie zuerst.
- **Vom 3D-Modell zur Hardware:** Takumi liefert Maße und Modell. Hotaru prüft die elektrische Sicherheit, Ritsu kontrolliert die Modell-/Testnachweise. Kiwi koordiniert den Teampartner (3D-Druck) nach geprüfter Drucker-, Profil- und Filamentwahl sowie Freigabe der Passformprüfung. Der Projektinhaber misst bzw. prüft bei Bedarf die Passform und übernimmt die elektrische Verkabelung erst nach Freigabe. Ritsu bewertet tatsächliche Nachweise.
- **Vom Netzwerk zur Abgabe:** Kazane prüft Wetter, MQTT und das lokale Netz. Ritsu dokumentiert tatsächliche Prüfergebnisse, Koyori gleicht sie mit der Schulaufgabe ab, und Kiwi entscheidet über die Integration.

Eine Übergabe ist also nicht einfach „fertig“: Der Empfänger prüft die konkrete Version und die Nachweise. Was nicht ausgeführt oder bestätigt wurde, bleibt offen. Die [technischen Verträge](engineering-contracts.md) beschreiben diese Regeln genauer.

Unsere [Erfahrungen und Lernregeln](lessons-learned.md) halten fest, was bei tatsächlichen Prüfungen gelang oder scheiterte und was wir beim nächsten Mal wiederholen oder vermeiden. Simulationen sind kein Hardware-Nachweis.

Für jede tatsächliche Teambesprechung bereitet jede Fachleitung (auch Kiwi) fünf unterschiedliche, sinnvolle Themen und weitere wichtige offene Punkte mit Nachweisen oder klar benannten Fragen vor. Fehlen Themen, wird die genaue Lücke genannt, statt etwas zu erfinden. Doppelte Themen werden mit Herkunft zusammengefasst, offene Punkte behalten Verantwortliche. Die Projektleitung erhält danach genau zwei Sätze über die wichtigste Diskussion und die tatsächliche Entscheidung bzw. den nächsten Schritt.

## Wie du mithelfen kannst

- Lies zuerst die [Partner-Übersicht](partner-briefing-de.md) und die [Installationsanleitung](installation-de.md). Die öffentliche Dokumentation kannst du unabhängig von einem Zugang zum internen Entwickler-HQ lesen.
- Wenn du später einen separat bestätigten Projektzugang erhältst, kannst du Kiwi eine Projektfrage stellen, deine eigenen Aufgaben ansehen, dazu einen Nachweis einreichen oder Arbeit bei einer bestimmten tatsächlich registrierten Rolle anfragen. Beispiel: „Kiwi, kannst du Ritsu die Installation meines Pi prüfen lassen?“ Kiwi prüft und koordiniert; deine Anfrage startet nicht automatisch einen Arbeitsauftrag oder eine Änderung.
- Diese Übersicht ist keine Einladung und kein neuer Zugang. Persönliche Chats, Passwörter und private Informationen gehören nicht in Projekt-Nachrichten. Die [Projekt-Kommunikationsregeln](project-channel-policy.md) sind die vorgesehene Richtlinie, kein Nachweis einer schon implementierten Freischaltung.
- Verwendet für tatsächliche Funktionen und Tests die [Anforderungs- und Nachweisliste](requirements-matrix.md); die Zuständigkeit einer Rolle bedeutet nicht, dass die zugehörige Funktion schon fertig oder physisch geprüft ist.

## Wie diese Übersicht aktuell bleibt

Koyori aktualisiert die Erläuterungen bei geprüften Rollenänderungen. Die Namen, Kennungen, Rollenfassungen, Zuordnungen und geplanten Plätze werden aus der [Rollenliste](../agents/manifest.json) und den [geplanten Plätzen](../agents/planned-seats.json) reproduzierbar übernommen. Die Übersetzungen werden bei jeder betroffenen Rollenänderung bewusst geprüft; die Prüfung schlägt fehl, wenn eine Rolle oder Version nicht übersetzt ist.

```sh
python3 scripts/update_team_rundown.py --write
python3 scripts/update_team_rundown.py --check
python3 scripts/validate_roster.py
```

Nur aus dem Projektordner ausführen. `--write` erzeugt diese Datei neu, `--check` prüft sie ohne Änderung. Die Rollenprüfung prüft diese Übersicht ebenfalls. Bei Änderungen zuerst die geprüften Rollen-Dateien und die deutsche Beschreibung aktualisieren, anschließend erzeugen und prüfen. Kiwi integriert den geprüften Stand. Keine Echtzeitdaten, privaten Chatverläufe oder Arbeitsstatus werden daraus abgeleitet.
