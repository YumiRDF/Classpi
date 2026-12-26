# ClassPi – unser 5-Minuten-Marktplatzauftritt

**Entwurf v1.0 · Stand: 25. Dezember 2026 · Gruppe 04 · Marktplatz: 29. Januar 2027**

Für uns beide zum Üben. Unser Ziel: Interessierten zeigen, wie ClassPi hilft, das Raumklima zu verstehen und rechtzeitig zu lüften. Wir erklären selbst, was passiert; niemand muss den Text auswendig lernen.

**Heute nachgewiesen:** ClassPi wurde auf unserem echten Raspberry Pi installiert. Die Webseite lief über das lokale Netzwerk in Windows Chrome, mit getrennten simulierten Sensorwerten, Historie, Statistik und schreibgeschützten Einstellungen. Gespeicherte simulierte Daten blieben nach einem Programmneustart erhalten. Das ist ein **MOCK-Prototyp**, kein Nachweis echter Messungen oder einer funktionierenden physischen Ampel. [Was genau geprüft wurde](evidence/2026-12-25-pi-mock-install.md). Die folgende Generalprobe ist geplant, noch nicht durchgeführt.

## Vor der Probe

- Person A übernimmt den Einstieg und die Messwerte, Person B die Auswertung und Lüftung. Zum Schluss erklären wir gemeinsam Betrieb und Vernetzung.
- Auf einem für die Probe freigegebenen Pi den ausdrücklich genehmigten vollständigen Git-Commit (40 kleingeschriebene Hexadezimalzeichen) verwenden. Im selben Bash-Terminal die zentrale Prüffunktion `classpi_source_guard` aus der [Installationsanleitung](installation-de.md) unverändert definieren und `APPROVED_SHA` auf diesen Commit setzen. Sie verlangt eine erfolgreiche Git-HEAD-Prüfung mit exakter Übereinstimmung und einen erfolgreich geprüften sauberen Projektordner, auch ohne unversionierte Dateien. Bei bereits eingerichtetem Mock-Prototyp im Projektordner `classpi_source_guard && bash scripts/start-pi.sh --lan` ausführen und nur bei erfolgreichem Start die im Terminal ausgegebene Adresse auf einem PC im erlaubten privaten Netzwerk öffnen. Bei fehlender Funktion, fehlender Freigabe oder einem Fehler: STOPP, nicht ohne Prüfung starten. Im neuen Terminal dieselbe Funktion mit derselben Freigabe erneut definieren. Keine zweite Instanz starten, wenn der Dienst schon läuft. Kein öffentlicher Zugriff, kein unfreigegebener Live-Modus, keine Verkabelung für die Probe.
- Vorab den sichtbaren MOCK-Hinweis und die drei Ansichten prüfen. Für den endgültigen Auftritt müssen wir den Ablauf auf dem tatsächlich freigegebenen Release und die noch offenen Funktionen erneut prüfen. Kein Passwort oder privates Netzwerkdetail im Vortrag oder in Screenshots zeigen.

## Ablauf: genau fünf Minuten

| Zeit | Wer | Zeigen und in eigenen Worten erklären |
|---|---|---|
| 0:00–0:45 | A | **Overview öffnen.** „Bei schlechter Raumluft wollen wir nicht raten, sondern Messdaten nutzen. Unser Pi sammelt Messwerte und stellt sie für Handy und PC als Webseite bereit. Heute zeigen wir das mit simulierten Daten.“ Den MOCK-Hinweis zeigen; Handy-Ansicht erst als getestet bezeichnen, nachdem sie wirklich geprüft wurde. |
| 0:45–1:30 | A | Die beiden getrennten Sensoranzeigen zeigen. DHT22 und BME280 sollen jeweils Temperatur (°C) und relative Luftfeuchte (%) messen; beim BME280 kommt Luftdruck (hPa) dazu. Quelle, Zeit und Gültigkeit bleiben erhalten, damit wir unabhängige Messungen vergleichen und fehlende Werte erkennen können. Datenweg: Sensor → Python auf dem Pi → SQLite-Datenbank → Webseite. Heute sind es simulierte Quellen. [Sensoren](components/sensors.md), [Backend](components/backend.md). |
| 1:30–2:30 | B | **History öffnen.** Diagramm, ausgewählten Zeitraum und Statistik erklären. Der Mittelwert fasst gültige Werte einer bestimmten Messreihe zusammen; Minimum, Maximum und Anzahl ergänzen ihn. Keine Mittelwerte als Einzelmessung ausgeben. Die SQLite-Historie bleibt beim Neustart des Programms erhalten; hier ist das mit simulierten Werten tatsächlich beobachtet worden. [Speicherung und Analyse](components/backend.md), [Dashboard](components/dashboard.md). |
| 2:30–3:30 | B | **Overview → Settings.** Lüftungsempfehlung und Einstellungen zeigen. Gemeinsame Software-Regeln sollen aus aktuellen Messwerten Grün/Gelb/Rot ableiten; ein geänderter Grenzwert soll die automatische Entscheidung beeinflussen. Bei fehlenden/alten Werten keine sichere Grün-Anzeige vortäuschen. Heute ist die LED-Ansteuerung simuliert und das Ändern der Einstellungen im LAN gesperrt. Echte LED-Farben und erlaubte Änderungen erst nach bestätigter Prüfung vorführen. [Lüftungslogik](components/backend.md), [Ampel](hardware/traffic-light.md). |
| 3:30–4:15 | A | **Overview / Status.** Open-Meteo soll Wetterdaten für den gewählten Ort liefern; das ist keine Messung im Klassenraum. MQTT soll fünf einzelne rohe Messwerte (zwei pro Temperatursensor, plus BME280-Druck) unter getrennten Themen zur Schule übertragen, Gruppe **04**. Heute ist Wetter nicht konfiguriert und MQTT deaktiviert, keine Übertragung an den Schulserver. Bei Internetausfall sollen lokale Erfassung und Lüftungsregeln weiterarbeiten; hierfür gibt es bisher kontrollierte Tests, keine bestätigte Schulanbindung. [Integration](components/integrations.md). |
| 4:15–5:00 | B, dann A | B erklärt: Pi ohne Bildschirm ist das Ziel; SSH erlaubt Wartung vom eigenen PC, der spätere Dienst soll automatisch beim Booten starten. Der bestehende Pi lief im Vordergrund; Headless-Boot, Dienst und Wartungsablauf sind noch nicht vollständig geprüft. A schließt: GitHub enthält Code und Installationsanleitung; KI hat uns bei Planung, Programmierung und Tests unterstützt, wir tragen Verantwortung für Verständlichkeit, Hardware und beobachtete Ergebnisse. [Betrieb](components/deployment.md), [README](../README.md), [KI-Einsatz](ai-use-summary.md). |

## Wenn etwas ausfällt

- **Internet oder Schulserver nicht erreichbar:** Wetter-/MQTT-Status erklären; lokale Webseite und vorhandene Historie nur zeigen, wenn sie in diesem Moment funktionieren. Keine erfolgreiche externe Verbindung behaupten.
- **Webseite im LAN nicht erreichbar:** Fehlersituation klar benennen. Falls möglich, die vorab geprüfte lokale Mock-Variante aus der [Installationsanleitung](installation-de.md) nutzen. Sonst vorbereitete, aktualisierte und anonymisierte Screenshots oder den Datenweg auf Papier zeigen. Beschriftung: „Aufnahme vom …, MOCK“, bzw. „früher geprüfte Aufnahme“ mit tatsächlichem Modus; keine Aufnahme als Livebild ausgeben. Solche Ersatzmaterialien müssen wir noch erstellen und testen.
- **Sensor/LED nicht bereit:** Nicht improvisieren oder umverkabeln. Den fehlenden Nachweis offen benennen und nur mit deutlich erkennbarem Mock-Modus die geplante Funktion erklären.

## Gegenseitig abfragen (beide beantworten alles selbst)

1. Warum gibt es zwei unabhängige Sensoren, und welcher misst zusätzlich Luftdruck?
2. Wie kommen Messung, Uhrzeit und Einheit vom Pi bis zur Webseite? Was bleibt nach einem Neustart erhalten?
3. Was bedeutet der Mittelwert, und was tun wir bei fehlenden Messwerten?
4. Wieso müssen Webseite und Ampel dieselbe Entscheidung verwenden? Warum beweist ein Software-Befehl noch nicht, dass die echte Lampe leuchtet?
5. Worin unterscheiden sich Open-Meteo, unsere Raummessung und die rohen MQTT-Werte? Warum darf Gruppe `04` nicht zu `4` werden?
6. Was bedeutet „headless“, wofür nutzen wir SSH und was passiert, wenn Internet fehlt? Was haben wir getestet, was ist noch offen und wie hat KI geholfen?

## Probenprotokoll (erst nach Beobachtung ausfüllen)

- Datum, geprüfter Git-Commit, Umgebung/Gerät, Modus: ____________________
- Person A/B, tatsächliche Dauer, beide erklären die sechs Fragen: ____________________
- Tatsächlich gezeigte Ansichten/Funktionen, Ergebnisse und Nachweislinks: ____________________
- Nicht gezeigte oder fehlgeschlagene Funktionen; geübter Ersatzablauf: ____________________
- Offene Punkte und nächste Probe: ____________________

Vor der endgültigen Freigabe prüfen wir **alle** Anforderungen anhand der [Anforderungsliste](requirements-matrix.md) und des [Testplans](test-plan.md) (`SC-017`, `REL-05`). Insbesondere echte Sensoren/Ampel, einstellbare Lüftung, Handy, Headless-Neustart/SSH-Wartung, Wetter, Schul-MQTT, Langzeitspeicherung, frische Partner-Installation sowie Abgabe und KI-Dokumentation brauchen noch die jeweils vorgesehenen Nachweise. Erst die wirklich durchgeführte gemeinsame Probe und das geprüfte Release erlauben die Freigabe; diese Anleitung ist kein bestandener Präsentationstest.
