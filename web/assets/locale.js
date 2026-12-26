/* Local EN/DE interface dictionary. No network, translation service, telemetry mutation or credential persistence. */
"use strict";
globalThis.ClassPiLocale = (() => {
  const de = Object.freeze({
    "ClassPi — Room climate monitor": "ClassPi — Raumklimamonitor",
    "Skip to content": "Zum Inhalt springen",
    "ClassPi room climate monitor, overview": "ClassPi Raumklimamonitor, Übersicht",
    "Room climate monitor": "Raumklimamonitor",
    "Main navigation": "Hauptnavigation",
    "Interface language": "Sprache der Oberfläche",
    "Overview": "Übersicht", "History": "Verlauf", "Settings": "Einstellungen",
    "Mode unknown": "Modus unbekannt", "Connecting": "Verbindung wird aufgebaut",
    "Waiting for the local service": "Warte auf den lokalen Dienst",
    "Measurement mode has not been confirmed.": "Der Messmodus ist noch nicht bestätigt.",
    "Connection lost": "Verbindung unterbrochen", "Retry": "Erneut versuchen",
    "INDOOR ENVIRONMENT": "RAUMUMGEBUNG",
    "Room climate": "Raumklima",
    "Two independent sensors. One clear ventilation recommendation.": "Zwei unabhängige Sensoren. Eine klare Lüftungsempfehlung.",
    "Last status received": "Letzter empfangener Status", "Not yet connected": "Noch nicht verbunden",
    "Waiting for settings": "Warte auf Einstellungen", "VENTILATION GUIDANCE": "LÜFTUNGSEMPFEHLUNG",
    "Recommendation": "Empfehlung", "Unavailable": "Nicht verfügbar",
    "Desired level not available": "Sollstufe nicht verfügbar",
    "Waiting for readings": "Warte auf Messwerte",
    "The local service will calculate a recommendation from sensor measurements.": "Der lokale Dienst berechnet die Empfehlung anhand der Sensormesswerte.",
    "No decision received.": "Keine Entscheidung empfangen.",
    "LED command": "LED-Befehl", "No result received": "Kein Ergebnis empfangen", "Unknown": "Unbekannt",
    "Physical illumination not independently verified.": "Die tatsächliche LED-Beleuchtung wurde nicht unabhängig überprüft.",
    "RAW MEASUREMENTS": "ROHMESSWERTE", "Independent sensors": "Unabhängige Sensoren", "Indoor": "Innenraum",
    "Latest separate attempts, not blended or averaged.": "Jeweils letzter separater Messversuch, nicht vermischt oder gemittelt.",
    "Waiting for DHT22 and BME280 readings.": "Warte auf Messwerte von DHT22 und BME280.",
    "RECORDED DATA": "AUFGEZEICHNETE DATEN", "Room trends": "Raumklimaverlauf", "Explore history": "Verlauf ansehen",
    "History has not been loaded.": "Der Messverlauf wurde noch nicht geladen.",
    "Recent measurement history": "Aktueller Messverlauf", "Waiting for recorded history.": "Warte auf aufgezeichnete Messwerte.",
    "OUTSIDE · MODEL DATA": "AUSSEN · MODELLDATEN", "Weather": "Wetter",
    "Waiting for weather status.": "Warte auf Wetterstatus.", "Source:": "Quelle:",
    "DEVICE & CONNECTIONS": "GERÄT & VERBINDUNGEN", "System health": "Systemzustand",
    "Waiting for service status.": "Warte auf Dienststatus.",
    "Ventilation advice uses the configured temperature and humidity thresholds. It is not a direct measurement of CO₂ or an air-safety certification.": "Die Lüftungsempfehlung beruht auf den eingestellten Temperatur- und Feuchte-Grenzwerten. Sie ist keine direkte CO₂-Messung und keine Bestätigung der Luftsicherheit.",
    "MEASUREMENT ARCHIVE": "MESSARCHIV", "Room history": "Raumklima-Verlauf",
    "Compare recorded indoor readings without losing individual sensor identity.": "Aufgezeichnete Innenraumwerte vergleichen, ohne die Zuordnung zum einzelnen Sensor zu verlieren.",
    "TIME SERIES": "ZEITREIHE", "Measurement trends": "Messwertverlauf", "Refresh": "Aktualisieren",
    "Measurement": "Messgröße", "Temperature (°C)": "Temperatur (°C)", "Humidity (% RH)": "Luftfeuchte (% rF)", "Pressure (hPa)": "Luftdruck (hPa)",
    "Time range": "Zeitraum", "1h": "1 h", "24h": "24 h", "7d": "7 T", "30d": "30 T", "Sensors": "Sensoren",
    "Selected measurement chart": "Diagramm der ausgewählten Messgröße",
    "Each plotted point is the mean of valid readings in the shown time bucket. Gaps are missing readings; missing values are never replaced with zero. Use the chart's left/right arrow keys, Home and End, pointer or touch to inspect a bucket.": "Jeder Punkt ist der Mittelwert gültiger Messwerte im dargestellten Zeitintervall. Lücken bedeuten fehlende Messwerte; diese werden niemals durch Null ersetzt. Mit Pfeiltasten, Pos1 und Ende, Maus oder Touch lassen sich die Intervalle prüfen.",
    "SELECTED INTERVAL": "AUSGEWÄHLTER ZEITRAUM", "Statistics": "Statistik",
    "Statistics use the server's whole-period valid sample summary.": "Die Statistik verwendet die serverseitige Zusammenfassung aller gültigen Messwerte im gesamten gewählten Zeitraum.",
    "No statistics received yet.": "Noch keine Statistik empfangen.", "VENTILATION POLICY": "LÜFTUNGSREGELN",
    "Review the authoritative thresholds shared by the dashboard and LED decision engine.": "Die verbindlichen Grenzwerte für Dashboard und LED-Entscheidung prüfen.",
    "Current revision": "Aktuelle Revision", "Not loaded": "Nicht geladen", "Loading settings": "Einstellungen werden geladen",
    "Configuration access is read-only until confirmed.": "Der Zugriff auf die Konfiguration ist bis zur Bestätigung schreibgeschützt.",
    "TEMPERATURE & HUMIDITY": "TEMPERATUR & LUFTFEUCHTE", "Thresholds": "Grenzwerte", "Shared policy": "Gemeinsame Regeln",
    "The server evaluates sensor readings and computes the recommendation. Yellow is the caution threshold, red requests ventilation.": "Der Server wertet die Sensorwerte aus und berechnet die Empfehlung. Gelb ist die Warnschwelle, Rot fordert zum Lüften auf.",
    "Difference":"Differenz", "Tolerance":"Toleranz", "Value":"Wert", "Threshold":"Schwelle",
    "Temperature": "Temperatur", "Relative humidity": "Relative Luftfeuchte", "Pressure": "Luftdruck",
    "Yellow < red, measured in °C.": "Gelb < Rot, gemessen in °C.", "Yellow < red, measured in % RH.": "Gelb < Rot, gemessen in % rF.",
    "Yellow threshold (°C)": "Gelbe Schwelle (°C)", "Red threshold (°C)": "Rote Schwelle (°C)",
    "Yellow threshold (%)": "Gelbe Schwelle (%)", "Red threshold (%)": "Rote Schwelle (%)",
    "Advanced threshold behavior": "Erweiterte Grenzwertregeln",
    "Hysteresis helps prevent rapid switching near threshold boundaries. Disagreement tolerances identify conflicting readings; they do not merge sources.": "Die Hysterese verhindert schnelles Umschalten nahe den Grenzwerten. Abweichungstoleranzen erkennen widersprüchliche Messwerte; sie führen keine Sensorquellen zusammen.",
    "Temperature hysteresis (°C)": "Temperaturhysterese (°C)", "Humidity hysteresis (% points)": "Feuchtehysterese (Prozentpunkte)",
    "Temperature disagreement (°C)": "Temperaturabweichung (°C)", "Humidity disagreement (% points)": "Feuchteabweichung (Prozentpunkte)",
    "Edit thresholds": "Grenzwerte bearbeiten", "Reload saved settings": "Gespeicherte Einstellungen neu laden",
    "Admin access token": "Admin-Zugriffstoken", "Required to save": "Zum Speichern erforderlich",
    "Only enter an approved admin credential. The page never stores it; it is sent only with this settings request.": "Nur freigegebene Admin-Zugangsdaten eingeben. Die Seite speichert sie nicht; sie werden ausschließlich mit dieser Einstellungsanfrage gesendet.",
    "This connection is not encrypted. Use only a reviewed, trusted administration route.": "Diese Verbindung ist unverschlüsselt. Nur einen geprüften, vertrauenswürdigen Administrationsweg verwenden.",
    "Save changes": "Änderungen speichern", "Cancel edit": "Bearbeitung abbrechen", "Discard draft and reload": "Entwurf verwerfen und neu laden",
    "READ-ONLY CONFIGURATION": "SCHREIBGESCHÜTZTE KONFIGURATION", "Sampling": "Messwerterfassung",
    "Sampling interval": "Messintervall", "Freshness limit": "Aktualitätsgrenze",
    "Sampling settings are server-managed in this release.": "Die Erfassungseinstellungen werden in dieser Version serverseitig verwaltet.",
    "HOW IT WORKS": "SO FUNKTIONIERT ES", "One shared decision": "Eine gemeinsame Entscheidung",
    "Saving thresholds changes the backend policy. The LED and dashboard use the same reported decision ID.": "Beim Speichern der Grenzwerte ändern sich die serverseitigen Regeln. LED und Dashboard verwenden dieselbe gemeldete Entscheidungs-ID.",
    "Actual illumination has to be independently observed. A successful software command is not physical proof.": "Die tatsächliche Beleuchtung muss unabhängig beobachtet werden. Ein erfolgreicher Softwarebefehl ist kein physischer Nachweis.",
    "Settings are local and require authorization for changes. Do not expose this service to the public internet.": "Die Einstellungen sind lokal; Änderungen erfordern eine Berechtigung. Diesen Dienst nicht öffentlich im Internet bereitstellen.",
    "Last hour": "Letzte Stunde", "Last 24 hours": "Letzte 24 Stunden", "Last 7 days": "Letzte 7 Tage", "Last 30 days": "Letzte 30 Tage",
    "Not configured": "Nicht konfiguriert", "Permission denied": "Zugriff verweigert", "Device not detected": "Gerät nicht erkannt", "Unexpected sensor chip": "Unerwarteter Sensorchip",
    "Request timed out": "Zeitüberschreitung der Anfrage", "Checksum error": "Prüfsummenfehler", "Read failed": "Messversuch fehlgeschlagen", "Invalid reading": "Ungültiger Messwert", "Driver error": "Treiberfehler",
    "Weather location not configured": "Wetterstandort nicht konfiguriert", "Invalid weather location": "Ungültiger Wetterstandort",
    "Network unavailable": "Netzwerk nicht verfügbar", "Service rate limit": "Anfragelimit erreicht", "External service error": "Fehler des externen Dienstes",
    "Invalid external response": "Ungültige externe Antwort", "Some weather values are unavailable": "Einige Wetterwerte sind nicht verfügbar",
    "Clock inconsistency": "Abweichung der Systemzeit", "Weather cache write error": "Fehler beim Speichern der Wetterdaten",
    "Broker configuration missing": "Broker-Konfiguration fehlt", "Broker configuration not confirmed": "Broker-Konfiguration nicht bestätigt",
    "Invalid configuration": "Ungültige Konfiguration", "Connection timed out": "Zeitüberschreitung der Verbindung",
    "TLS connection failed": "TLS-Verbindung fehlgeschlagen", "Authentication failed": "Authentifizierung fehlgeschlagen", "Broker rejected connection": "Broker hat die Verbindung abgelehnt",
    "Publish failed": "Veröffentlichung fehlgeschlagen", "Broker acknowledgement timed out": "Zeitüberschreitung der Broker-Bestätigung",
    "Publisher queue full": "Sendewarteschlange voll", "Sample expired before sending": "Messwert vor dem Versand veraltet", "Worker error": "Prozessfehler",
    "Reported component error": "Gemeldeter Komponentenfehler", "Not recorded": "Nicht aufgezeichnet", "Time period unavailable": "Zeitraum nicht verfügbar",
    "The request timed out or was interrupted.": "Die Anfrage wurde unterbrochen oder hat das Zeitlimit überschritten.",
    "The local service is temporarily unavailable.": "Der lokale Dienst ist vorübergehend nicht verfügbar.",
    "The request was not accepted by the service.": "Der Dienst hat die Anfrage nicht angenommen.",
    "Could not retrieve data from the local service.": "Daten konnten nicht vom lokalen Dienst abgerufen werden.",
    "MOCK · SIMULATED": "MOCK · SIMULIERT", "Simulation mode — not real room measurements": "Simulationsmodus — keine realen Raumklimamessungen",
    "The service reports mock mode. Sensor readings/history, any weather fixtures and successful LED commands are simulated; no physical operation is claimed.": "Der Dienst meldet Mock-Modus. Messwerte und Verlauf, etwaige Wetter-Testdaten sowie erfolgreiche LED-Befehle sind simuliert; ein physischer Betrieb ist nicht nachgewiesen.",
    "LIVE MODE": "LIVE-MODUS", "Last reported mode: live": "Zuletzt gemeldeter Modus: Live", "Live collection mode": "Live-Erfassungsmodus",
    "The currently displayed snapshot is last known, not a current reading.": "Der angezeigte Datenstand ist der zuletzt bekannte, kein aktueller Messwert.",
    "Check individual measurement quality, freshness and system status below.": "Messwertqualität, Aktualität und Systemzustand der einzelnen Quellen unten prüfen.",
    "Measurement mode not confirmed": "Messmodus nicht bestätigt",
    "No confirmed live or simulated service mode. Do not treat this display as current measurements.": "Weder Live- noch Simulationsmodus wurden bestätigt. Diese Anzeige nicht als aktuelle Messung verwenden.",
    "Local service online": "Lokaler Dienst erreichbar", "Connection lost — last known snapshot": "Verbindung unterbrochen — letzter bekannter Datenstand",
    "Cannot reach local service": "Lokaler Dienst nicht erreichbar", "Sampling interval not loaded": "Messintervall nicht geladen",
    "No current desired LED level available": "Keine aktuelle LED-Sollstufe verfügbar",
    "Within configured thresholds": "Innerhalb eingestellter Grenzwerte", "Ventilation caution": "Lüftung: Vorsicht", "Ventilate now": "Jetzt lüften",
    "Fresh inputs": "Aktuelle Eingangswerte", "Degraded inputs": "Eingangswerte eingeschränkt", "Stale inputs": "Veraltete Eingangswerte", "Inputs unavailable": "Eingangswerte nicht verfügbar",
    "Caution fallback: fresh, usable readings are not available. Check both sensors and system health.": "Warnstufe bei fehlenden Daten: Keine aktuellen, nutzbaren Messwerte. Beide Sensoren und den Systemzustand prüfen.",
    "Some inputs are missing, stale or disagreeing. The backend reports this recommendation with degraded confidence.": "Einige Eingangswerte fehlen, sind veraltet oder weichen voneinander ab. Der Server meldet diese Empfehlung mit eingeschränkter Verlässlichkeit.",
    "The latest temperature and humidity inputs are within the configured thresholds.": "Die aktuellen Temperatur- und Feuchtewerte liegen innerhalb der eingestellten Grenzwerte.",
    "The backend recommends action based on the configured temperature and humidity policy.": "Der Server empfiehlt eine Maßnahme anhand der eingestellten Temperatur- und Feuchteregeln.",
    "The local service could not be refreshed. This is not a current ventilation recommendation.": "Der lokale Dienst konnte nicht aktualisiert werden. Dies ist keine aktuelle Lüftungsempfehlung.",
    "Last known · not current": "Zuletzt bekannt · nicht aktuell", "Recommendation unavailable": "Empfehlung nicht verfügbar",
    "No usable current recommendation was reported. Check system status.": "Keine nutzbare aktuelle Empfehlung gemeldet. Systemzustand prüfen.",
    "No confirmed decision received.": "Keine bestätigte Entscheidung empfangen.", "No confirmed command result": "Kein bestätigtes Befehlsergebnis",
    "Pending / older": "Ausstehend / älter", "No result for the latest decision; prior command not shown as applied.": "Kein Ergebnis für die letzte Entscheidung; der vorherige Befehl wird nicht als angewendet angezeigt.",
    "Simulated": "Simuliert", "Simulated command completed; no real GPIO access.": "Simulierter Befehl abgeschlossen; kein echter GPIO-Zugriff.",
    "Command sent": "Befehl gesendet", "GPIO write completed; physical light is not verified.": "GPIO-Schreibvorgang abgeschlossen; tatsächliche LED-Beleuchtung nicht überprüft.",
    "Pending": "Ausstehend", "Command is in progress.": "Befehl wird ausgeführt.", "Command failed": "Befehl fehlgeschlagen",
    "LED command returned an error.": "Der LED-Befehl meldete einen Fehler.", "Not attempted": "Nicht versucht", "No command dispatched.": "Kein Befehl gesendet.",
    "Command result or mode could not be confirmed.": "Befehlsergebnis oder Modus konnten nicht bestätigt werden.",
    "Last known": "Zuletzt bekannt", "Stale / freshness unconfirmed": "Veraltet / Aktualität unbestätigt", "Valid · fresh": "Gültig · aktuell",
    "No attempt yet": "Noch kein Messversuch", "% RH": "% rF", "No connection": "Keine Verbindung", "Waiting": "Warte",
    "Partial reading": "Teilweiser Messwert", "Fresh": "Aktuell", "Stale / unavailable": "Veraltet / nicht verfügbar",
    "Latest attempt": "Letzter Messversuch", "Last valid attempt": "Letzter gültiger Messversuch",
    "Conditions unavailable": "Wetterlage nicht verfügbar", "Clear sky": "Klarer Himmel", "Mainly clear": "Überwiegend klar", "Partly cloudy": "Teilweise bewölkt", "Overcast": "Bedeckt", "Fog": "Nebel", "Rime fog": "Reifnebel",
    "Light drizzle": "Leichter Nieselregen", "Drizzle": "Nieselregen", "Dense drizzle": "Starker Nieselregen", "Freezing drizzle": "Gefrierender Nieselregen",
    "Light rain": "Leichter Regen", "Rain": "Regen", "Heavy rain": "Starker Regen", "Freezing rain": "Gefrierender Regen", "Heavy freezing rain": "Starker gefrierender Regen",
    "Light snowfall": "Leichter Schneefall", "Snowfall": "Schneefall", "Heavy snowfall": "Starker Schneefall", "Snow grains": "Schneegriesel",
    "Light rain showers": "Leichte Regenschauer", "Rain showers": "Regenschauer", "Heavy rain showers": "Starke Regenschauer", "Snow showers": "Schneeschauer", "Heavy snow showers": "Starke Schneeschauer",
    "Thunderstorm": "Gewitter", "Thunderstorm with hail": "Gewitter mit Hagel", "Thunderstorm with heavy hail": "Gewitter mit starkem Hagel",
    "Disabled": "Deaktiviert", "Fresh model data": "Aktuelle Modelldaten", "Stale weather": "Veraltete Wetterdaten",
    "Weather is disabled.": "Wetterfunktion deaktiviert.", "Weather location is not configured.": "Wetterstandort ist nicht konfiguriert.",
    "No usable weather snapshot yet.": "Noch keine nutzbaren Wetterdaten.", "Feels like": "Gefühlt", "Humidity": "Luftfeuchte", "Wind": "Wind", "Recent precipitation": "Letzter Niederschlag",
    "Model valid time": "Gültigkeitszeit des Modells", "Fetched": "Abgerufen", "Last known modeled conditions — not current.": "Zuletzt bekannte modellierte Wetterlage — nicht aktuell.",
    "Precipitation is for the preceding provider interval, not a daily total. Conditions are modeled, not a room sensor.": "Der Niederschlag bezieht sich auf das vorherige Anbieterintervall, nicht auf die Tagessumme. Die Wetterlage ist modelliert und stammt nicht von einem Raumsensor.",
    "Starting": "Startet", "Running": "Läuft", "OK": "OK", "Degraded": "Eingeschränkt", "Error": "Fehler", "Stopped": "Gestoppt", "Connected": "Verbunden", "Disconnected": "Getrennt",
    "Data collector": "Messwerterfassung", "History storage": "Messwertspeicher", "School MQTT": "Schul-MQTT",
    "Last stored sample": "Letzter gespeicherter Messwert", "Last database write": "Letzter Datenbankschreibvorgang", "Last publish attempt": "Letzter Sendeversuch",
    "Last broker ACK": "Letzte Broker-Bestätigung", "Skipped readings (this process)": "Übersprungene Messwerte (dieser Prozess)",
    "Connection or broker ACK does not prove teacher receipt.": "Verbindung oder Broker-Bestätigung beweisen nicht den Empfang durch die Lehrkraft.",
    "Loading recorded measurements…": "Aufgezeichnete Messwerte werden geladen…", "Measurement history unavailable.": "Messverlauf nicht verfügbar.",
    "No recorded history received.": "Kein aufgezeichneter Messverlauf empfangen.", "No valid readings in this selected interval.": "Keine gültigen Messwerte im gewählten Zeitraum.",
    "The selected sensor series report no valid samples. No values have been fabricated.": "Die ausgewählten Sensorreihen enthalten keine gültigen Messwerte. Es wurden keine Werte erfunden.",
    "No valid readings (0)": "Keine gültigen Messwerte (0)", "SIMULATED HISTORY": "SIMULIERTER MESSVERLAUF", "LIVE MODE HISTORY": "MESSVERLAUF IM LIVE-MODUS",
    "Local status not current. History reflects the last successful history response.": "Lokaler Status nicht aktuell. Der Messverlauf entspricht der letzten erfolgreichen Verlaufsantwort.",
    "Refreshing recorded history…": "Messverlauf wird aktualisiert…", "No valid samples were recorded in the selected interval.": "Im gewählten Zeitraum wurden keine gültigen Messwerte aufgezeichnet.",
    "Loading history from the local service…": "Messverlauf wird vom lokalen Dienst geladen…",
    "Loading statistics…": "Statistik wird geladen…", "No statistics for the selected interval.": "Keine Statistik für den gewählten Zeitraum.",
    "Statistics require a successful recorded-history response.": "Die Statistik benötigt eine erfolgreiche Antwort mit aufgezeichneten Messwerten.",
    "Mean": "Mittelwert", "Minimum": "Minimum", "Maximum": "Maximum", "Min": "Min.", "Max": "Max.", "Valid samples": "Gültige Messwerte",
    "History mode differs from current service mode. Inconsistent history was not displayed.": "Der Modus des Messverlaufs weicht vom aktuellen Dienstmodus ab. Widersprüchliche Daten wurden nicht angezeigt.",
    "Pressure is measured by BME280 only.": "Der Luftdruck wird nur mit dem BME280 gemessen.",
    "Loading authoritative settings": "Verbindliche Einstellungen werden geladen", "Configuration access remains read-only until confirmed.": "Konfiguration bleibt bis zur Bestätigung schreibgeschützt.",
    "Settings not refreshed": "Einstellungen nicht aktualisiert", "Configuration unavailable": "Konfiguration nicht verfügbar", "Read-only until configuration is retrieved.": "Schreibgeschützt, bis die Konfiguration abgerufen wurde.",
    "Settings revision changed": "Einstellungsrevision geändert", "Your draft remains here. Review current saved settings before trying another change.": "Der Entwurf bleibt erhalten. Vor einer weiteren Änderung die aktuell gespeicherten Einstellungen prüfen.",
    "Read-only dashboard": "Schreibgeschütztes Dashboard", "LAN visitors can view settings. Editing is only available through approved loopback administration.": "Im LAN können Einstellungen angezeigt werden. Änderungen sind nur über eine freigegebene lokale Loopback-Administration möglich.",
    "Server settings writes are disabled for this connection.": "Der Server erlaubt für diese Verbindung keine Einstellungsänderungen.",
    "A current server connection and confirmed mode are required to edit.": "Zum Bearbeiten sind eine aktuelle Serververbindung und ein bestätigter Modus erforderlich.",
    "Local administration available": "Lokale Administration verfügbar", "The server enables writes on this loopback origin. Save requires an approved admin credential.": "Der Server erlaubt Änderungen über diese Loopback-Verbindung. Zum Speichern sind freigegebene Admin-Zugangsdaten erforderlich.",
    "Saving…": "Speichert…", "Edit the thresholds, then enter your admin credential to save.": "Grenzwerte bearbeiten und anschließend zum Speichern die Admin-Zugangsdaten eingeben.",
    "Draft discarded. No settings request was made.": "Entwurf verworfen. Es wurde keine Einstellungsanfrage gesendet.",
    "Enter a finite numeric value.": "Einen endlichen Zahlenwert eingeben.",
    "Red must be higher than yellow.": "Die rote Schwelle muss höher als die gelbe sein.",
    "Hysteresis must be below the red–yellow gap and no greater than yellow.": "Die Hysterese muss kleiner als der Abstand zwischen Rot und Gelb und darf nicht größer als Gelb sein.",
    "Please correct the marked fields. Your changes have not been saved.": "Bitte die markierten Felder korrigieren. Änderungen wurden nicht gespeichert.",
    "No changed values to save.": "Keine geänderten Werte zum Speichern.", "An approved admin credential is required to save.": "Zum Speichern sind freigegebene Admin-Zugangsdaten erforderlich.",
    "Saving changes to the local service…": "Änderungen werden beim lokalen Dienst gespeichert…",
    "Admin credential not accepted. Your draft is retained; enter the correct credential to retry.": "Admin-Zugangsdaten nicht akzeptiert. Der Entwurf bleibt erhalten; zur Wiederholung korrekte Zugangsdaten eingeben.",
    "Writes are disabled for this connection. The draft has not been saved.": "Änderungen sind für diese Verbindung deaktiviert. Der Entwurf wurde nicht gespeichert.",
    "The server rejected these settings. Your draft is retained.": "Der Server hat die Einstellungen abgelehnt. Der Entwurf bleibt erhalten.",
    "Could not confirm the save. Your draft is retained. Reload saved settings if the request may have reached the server.": "Speichern konnte nicht bestätigt werden. Der Entwurf bleibt erhalten. Gespeicherte Einstellungen neu laden, falls die Anfrage den Server erreicht haben könnte.",
    "Service mode changed. Your draft is retained. Review saved settings before another change.": "Dienstmodus geändert. Der Entwurf bleibt erhalten. Vor einer weiteren Änderung die gespeicherten Einstellungen prüfen.",
    "Server settings revision changed. Your draft is retained; reload current settings before saving.": "Serverrevision geändert. Dein Entwurf bleibt erhalten; vor dem Speichern aktuelle Einstellungen neu laden.",
    "The previous status is old. Refreshing the local service.": "Der vorherige Status ist veraltet. Der lokale Dienst wird aktualisiert.",
    "Current sensor value unavailable.": "Aktueller Sensorwert nicht verfügbar.",
    "Sensor value is no longer fresh.": "Der Sensorwert ist nicht mehr aktuell.",
    "Sensors differ beyond configured tolerance.": "Sensorwerte weichen stärker als die eingestellte Toleranz voneinander ab.",
    "Recommendation held by hysteresis.": "Empfehlung aufgrund der Hysterese beibehalten.",
    "Configured red threshold reached.": "Eingestellte rote Schwelle erreicht.",
    "Configured yellow threshold reached.": "Eingestellte gelbe Schwelle erreicht.",
    "No usable fresh ventilation readings.": "Keine nutzbaren aktuellen Messwerte für die Lüftungsempfehlung.",
    "Both sensors report fresh temperature and humidity within configured thresholds.": "Beide Sensoren melden aktuelle Temperatur- und Feuchtewerte innerhalb der eingestellten Grenzwerte.",
    "A finite number is required.": "Ein endlicher Zahlenwert ist erforderlich.",
    "Hysteresis must be nonnegative, within its limit and below gap.": "Die Hysterese muss nichtnegativ sein, innerhalb ihrer Grenze und unter dem Schwellenabstand liegen.",
    "Reconnecting": "Verbindung wird wiederhergestellt",
  });
  const localeKey = "classpi.ui-language";
  let language = "en";
  let staticText = [], staticAttributes = [];
  const localized = (value) => {
    const input = String(value ?? "");
    if (language !== "de") return input;
    if (Object.hasOwn(de, input)) return de[input];
    // Only reviewed UI templates; arbitrary backend/user-authored text is never machine-translated.
    const templates = [
      [/^The service returned an error \((\d+)\)\.$/, (_, a) => "Der Dienst meldet einen Fehler (" + a + ")."],
      [/^(.+) Last successful response: (.+)\.$/, (_, a, b) => localized(a) + " Letzte erfolgreiche Antwort: " + b + "."],
      [/^(.+) No measurements have been received\.$/, (_, a) => localized(a) + " Es wurden keine Messwerte empfangen."],
      [/^Sampling: (.+)$/, (_, a) => "Messintervall: " + a],
      [/^Desired ventilation level: (green|yellow|red); not physical LED observation$/, (_, a) => "Lüftungs-Sollstufe: " + ({green:"Grün",yellow:"Gelb",red:"Rot"})[a] + "; keine Beobachtung der tatsächlichen LED."],
      [/^Last recommendation: (.+)$/, (_, a) => "Letzte Empfehlung: " + localized(a)],
      [/^Computed (.+) · Decision (.+)$/, (_, a, b) => "Berechnet " + a + " · Entscheidung " + b],
      [/^Decision ID: (.+)$/, (_, a) => "Entscheidungs-ID: " + a],
      [/^Last reported: (.+)$/, (_, a) => "Zuletzt gemeldet: " + localized(a)],
      [/^Command decision ID: (.+)$/, (_, a) => "Entscheidungs-ID des Befehls: " + a],
      [/^Command attempt completed (.+)\. Physical illumination not independently verified\.$/, (_, a) => "Befehlsversuch abgeschlossen " + a + ". " + de["Physical illumination not independently verified."]],
      [/^Raw measured value: (.+)$/, (_, a) => "Rohmesswert: " + a],
      [/^Unknown conditions \(code (\d+)\)$/, (_, a) => "Unbekannte Wetterlage (Code " + a + ")"],
      [/^(.+) · last validated snapshot retained\.$/, (_, a) => localized(a) + " · letzter geprüfter Datenstand bleibt erhalten."],
      [/^(.+)\.$/, (_, a) => Object.hasOwn(de,a) ? de[a] + "." : input],
      [/^Last known: (.+)$/, (_, a) => "Zuletzt bekannt: " + localized(a)],
      [/^(.+) chart in (.+)\. Use arrows, Home or End to inspect time buckets\.$/, (_, a, b) => "Diagramm " + localized(a) + " in " + b + ". Intervalle mit Pfeiltasten, Pos1 oder Ende prüfen."],
      [/^(DHT22|BME280) · No valid readings \(0\)$/, (_, a) => a + " · " + de["No valid readings (0)"]],
      [/^(DHT22|BME280) · Mean (.+) · Min (.+) · Max (.+) · (.+) valid$/, (_, a,b,c,d,e) => a + " · Mittelwert " + b + " · Min. " + c + " · Max. " + d + " · " + e + " gültig"],
      [/^(Temperature|Relative humidity|Pressure) · (.+)$/, (_, a,b) => localized(a) + " · " + localized(b)],
      [/^(.+) buckets · valid-sample means$/, (_, a) => a + "-Intervalle · Mittelwerte gültiger Messwerte"],
      [/^History refresh failed\. Showing the last received interval \((.+)\), not updated data\.$/, (_, a) => "Messverlauf konnte nicht aktualisiert werden. Letztes empfangenes Intervall (" + a + "), keine aktualisierten Daten."],
      [/^Loaded (.+)\. Missing intervals remain visible as gaps\.$/, (_, a) => "Geladen " + a + ". Fehlende Intervalle bleiben als Lücken sichtbar."],
      [/^Server-computed whole-period summary · SIMULATED DATA · (.+)$/, (_, a) => "Serverseitige Zusammenfassung des gesamten Zeitraums · SIMULIERTE DATEN · " + a],
      [/^Server-computed whole-period summary · (.+)$/, (_, a) => "Serverseitige Zusammenfassung des gesamten Zeitraums · " + a],
      [/^Authoritative summary: (.+)$/, (_, a) => "Verbindliche Zusammenfassung: " + a],
      [/^(.+) Any retained settings or draft are not confirmed current\.$/, (_, a) => localized(a) + " Gespeicherter Datenstand oder Entwurf sind nicht als aktuell bestätigt."],
      [/^Enter a value from (.+) to (.+)\.$/, (_, a,b) => "Einen Wert zwischen " + a + " und " + b + " eingeben."],
      [/^Enter a value greater than (.+) to (.+)\.$/, (_, a,b) => "Einen Wert größer als " + a + " und höchstens " + b + " eingeben."],
      [/^Saved revision (\d+)\. Waiting for the newly reported ventilation decision and LED command\.$/, (_, a) => "Revision " + a + " gespeichert. Warte auf die neu gemeldete Lüftungsentscheidung und den LED-Befehl."],
      [/^Saved settings have changed(?: \(server revision (\d+)\))?\. Your draft is retained\. Discard and reload current settings before applying a new change\.$/, (_, a) => "Gespeicherte Einstellungen wurden geändert" + (a ? " (Serverrevision " + a + ")" : "") + ". Der Entwurf bleibt erhalten. Vor einer neuen Änderung verwerfen und aktuelle Einstellungen neu laden."],
      [/^Yellow threshold must be between 0 and (\d+)\.$/, (_, a) => "Die gelbe Schwelle muss zwischen 0 und " + a + " liegen."],
      [/^Red threshold must exceed yellow and be at most (\d+)\.$/, (_, a) => "Die rote Schwelle muss größer als Gelb und höchstens " + a + " sein."],
      [/^Disagreement tolerance must be positive, at most (\d+)\.$/, (_, a) => "Die Abweichungstoleranz muss positiv und höchstens " + a + " sein."],
    ];
    for (const [rule, fn] of templates) {
      const match = input.match(rule);
      if (match) {
        const output = fn(...match);
        if (output !== input) return output;
      }
    }
    return input;
  };
  function captureStatic() {
    if (typeof document === "undefined" || !document.body || typeof document.createTreeWalker !== "function") return;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode, raw = node.nodeValue, term = raw.trim();
      if (term && Object.hasOwn(de, term)) staticText.push([node, raw, term]);
    }
    for (const el of document.querySelectorAll("[aria-label], [placeholder], [title]")) {
      for (const name of ["aria-label", "placeholder", "title"]) {
        const raw = el.getAttribute(name);
        if (raw && Object.hasOwn(de, raw)) staticAttributes.push([el, name, raw]);
      }
    }
  }
  function applyStatic() {
    if (typeof document === "undefined" || !document.documentElement) return;
    document.documentElement.lang = language;
    document.title = localized("ClassPi — Room climate monitor");
    for (const [node, raw, term] of staticText) if (node.isConnected) node.nodeValue = raw.replace(term, localized(term));
    for (const [el, name, raw] of staticAttributes) if (el.isConnected) el.setAttribute(name, localized(raw));
    const select = document.getElementById("language-select");
    if (select) select.value = language;
  }
  function init() {
    try { if (typeof localStorage !== "undefined" && localStorage.getItem(localeKey) === "de") language = "de"; } catch { /* private browser without storage */ }
    captureStatic(); applyStatic();
  }
  function set(value) {
    language = value === "de" ? "de" : "en";
    try { if (typeof localStorage !== "undefined") localStorage.setItem(localeKey, language); } catch { /* storage optional */ }
    applyStatic();
  }
  return Object.freeze({ t: localized, init, set, language: () => language, formatLocale: () => language === "de" ? "de-DE" : "en-GB", has: text => Object.hasOwn(de, text) });
})();
