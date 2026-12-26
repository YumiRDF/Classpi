/* Smart Classroom browser frontend — same-origin REST v1, no hardware or external service calls. */
"use strict";

const $ = (id) => document.getElementById(id);
const SENSOR_IDS = ["dht22", "bme280"];
const SENSOR_LABEL = { dht22: "DHT22", bme280: "BME280" };
const METRICS = {
  temperature_c: { label: "Temperature", unit: "°C", sensors: SENSOR_IDS },
  humidity_pct: { label: "Relative humidity", unit: "%", sensors: SENSOR_IDS },
  pressure_hpa: { label: "Pressure", unit: "hPa", sensors: ["bme280"] },
};
const SENSOR_METRICS = {
  dht22: ["temperature_c", "humidity_pct"],
  bme280: ["temperature_c", "humidity_pct", "pressure_hpa"],
};
const SERIES_COLORS = { dht22: "#187168", bme280: "#734b83" };
const PERIODS = { "1h": 3_600_000, "24h": 86_400_000, "7d": 604_800_000, "30d": 2_592_000_000 };
const PERIOD_LABELS = { "1h": "Last hour", "24h": "Last 24 hours", "7d": "Last 7 days", "30d": "Last 30 days" };
const SETTING_KEYS = [
  "temperature_yellow_c", "temperature_red_c", "humidity_yellow_pct", "humidity_red_pct",
  "temperature_hysteresis_c", "humidity_hysteresis_pct", "temperature_disagreement_c", "humidity_disagreement_pct",
];
const MODE_VALUES = new Set(["mock", "live"]);
const DECISION_LEVELS = new Set(["green", "yellow", "red"]);
const DECISION_QUALITIES = new Set(["fresh", "degraded", "stale", "unavailable"]);
const STATUS_POLL_MS = 8_000;
const HISTORY_POLL_MS = 60_000;
const ERROR_LABELS = {
  not_configured: "Not configured", permission_denied: "Permission denied", not_detected: "Device not detected",
  chip_mismatch: "Unexpected sensor chip", timeout: "Request timed out", checksum_error: "Checksum error",
  read_error: "Read failed", invalid_sample: "Rejected source response", sample_id_conflict: "Conflicting sample ID", sample_write_failed: "Sample could not be stored", clock_uncertain: "Local clock continuity uncertain", clock_state_unavailable: "Clock state temporarily unavailable", invalid_value: "Invalid reading", driver_error: "Driver error",
  missing_location: "Weather location not configured", invalid_location: "Invalid weather location",
  network_error: "Network unavailable", rate_limited: "Service rate limit", http_error: "External service error",
  invalid_response: "Invalid external response", partial_response: "Some weather values are unavailable",
  clock_error: "Clock inconsistency", cache_io_error: "Weather cache write error",
  missing_configuration: "Broker configuration missing", unconfirmed_configuration: "Broker configuration not confirmed",
  invalid_configuration: "Invalid configuration", connect_timeout: "Connection timed out",
  tls_error: "TLS connection failed", auth_error: "Authentication failed", broker_rejected: "Broker rejected connection",
  publish_error: "Publish failed", ack_timeout: "Broker acknowledgement timed out", queue_full: "Publisher queue full",
  sample_expired: "Sample expired before sending", worker_error: "Worker error",
};
const state = {
  view: "overview",
  status: null, statusError: null, statusPending: false, statusQueued: false, lastStatusAt: null, statusTimer: null,
  history: null, historyError: null, historyPending: false, historyKey: null, historyLastAt: null,
  historyController: null, historyGeneration: 0, historyTimer: null,
  metric: "temperature_c", period: "24h", sensorSelection: [...SENSOR_IDS],
  settings: null, settingsError: null, settingsLoading: false, editing: false, saving: false, conflict: false,
};

const finite = (value) => typeof value === "number" && Number.isFinite(value);
const timestamp = (value) => Number.isSafeInteger(value) && value >= 0 && value <= 8_640_000_000_000_000;
const object = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
const modeOf = (value) => MODE_VALUES.has(value) ? value : null;
const knownMode = () => modeOf(state.status?.mode);
const statusCurrent = () => {
  const age = state.lastStatusAt === null ? Infinity : Date.now() - state.lastStatusAt;
  return Boolean(state.status && !state.statusError && age >= 0 && age <= STATUS_POLL_MS * 3);
};
// Exact UI localization; the fallback keeps standalone contract tests and no-JS-locale safe.
const tr = (value) => globalThis.ClassPiLocale?.t(value) ?? String(value ?? "");
const formatLocale = () => globalThis.ClassPiLocale?.formatLocale();
const localizedOutputs = new Map();
const text = (id, value) => { localizedOutputs.set(id, String(value)); $(id).textContent = tr(value); };
const hidden = (id, hide = true) => { $(id).hidden = hide; };

function element(tag, className = "", content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined && content !== null) node.textContent = tr(content);
  return node;
}
function setPill(node, label, tone = "neutral") {
  node.className = "pill " + tone;
  node.textContent = tr(label);
}
function errorLabel(value) {
  if (typeof value !== "string" || !value) return null;
  return ERROR_LABELS[value] || "Reported component error";
}
function numberText(value, precision = 1) {
  if (!finite(value)) return "—";
  return new Intl.NumberFormat(formatLocale(), { maximumFractionDigits: precision, minimumFractionDigits: precision }).format(value);
}
function integerText(value) {
  return Number.isSafeInteger(value) && value >= 0 ? new Intl.NumberFormat(formatLocale()).format(value) : "—";
}
function timeText(value) {
  if (!timestamp(value)) return "Not recorded";
  return new Intl.DateTimeFormat(formatLocale(), {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", timeZoneName: "short",
  }).format(new Date(value));
}
// The source check and original capture timestamps are different observations.
// Keep UTC explicit (including seconds) rather than silently folding one timestamp into another.
function utcTimeText(value) {
  if (!timestamp(value)) return "Not recorded";
  return new Intl.DateTimeFormat(formatLocale(), {year:"numeric",month:"short",day:"numeric",hour:"2-digit",minute:"2-digit",second:"2-digit",timeZone:"UTC",timeZoneName:"short"}).format(new Date(value));
}
function addUtcLine(container,label,value,extraClass="") {
  const line=addLine(container,label,utcTimeText(value),extraClass);
  if (timestamp(value)) line.title=new Date(value).toISOString();
  return line;
}
function periodText(from, to) {
  return timestamp(from) && timestamp(to) ? timeText(from) + " – " + timeText(to) : "Time period unavailable";
}
function durationText(seconds) {
  if (!finite(seconds) || seconds < 0) return "Unavailable";
  if (seconds >= 60 && seconds % 60 === 0) return numberText(seconds / 60, 0) + " min";
  return numberText(seconds, 0) + " s";
}
function metricValue(value, unit, decimals = 1) {
  return finite(value) ? numberText(value, decimals) + " " + tr(unit) : tr("Unavailable");
}
function empty(container, message) {
  container.replaceChildren(element("div", "empty-state", message));
}
function addLine(container, label, value, extraClass = "") {
  const line = element("span", "text-small muted " + extraClass, tr(label) + ": " + tr(value));
  container.append(line);
  return line;
}

class ApiError extends Error {
  constructor(status, envelope) {
    super("API request failed (" + status + ")");
    this.status = status;
    this.detail = object(envelope?.error) ? envelope.error : null;
  }
}
async function request(path, options = {}, externalSignal = null) {
  const controller = new AbortController();
  const onAbort = () => controller.abort();
  if (externalSignal?.aborted) controller.abort();
  else externalSignal?.addEventListener("abort", onAbort, { once: true });
  const timer = setTimeout(() => controller.abort(), 12_000);
  try {
    const response = await fetch(path, {
      ...options, signal: controller.signal, cache: "no-store", credentials: "same-origin",
      headers: { Accept: "application/json", ...(options.headers || {}) },
    });
    let body;
    try { body = await response.json(); }
    catch {
      if (!response.ok) throw new ApiError(response.status, null);
      throw new Error("The service did not return valid JSON.");
    }
    if (!response.ok) throw new ApiError(response.status, body);
    if (!object(body)) throw new Error("The service response has an unexpected shape.");
    return body;
  } finally {
    clearTimeout(timer);
    externalSignal?.removeEventListener("abort", onAbort);
  }
}
function failureMessage(error) {
  if (error?.name === "AbortError") return "The request timed out or was interrupted.";
  if (error instanceof ApiError) {
    if (error.status === 503) return "The local service is temporarily unavailable.";
    if (error.status === 422) return "The request was not accepted by the service.";
    return "The service returned an error (" + error.status + ").";
  }
  return "Could not retrieve data from the local service.";
}

function renderHeader() {
  const mode = knownMode();
  const badge = $("mode-badge");
  const provenance = $("provenance-banner");
  if (mode === "mock") {
    setPill(badge, "MOCK · SIMULATED", "mode-mock");
    provenance.className = "banner banner-mock";
    text("provenance-title", "Simulation mode — not real room measurements");
    text("provenance-detail", "The service reports mock mode. Sensor readings/history, any weather fixtures and successful LED commands are simulated; no physical operation is claimed.");
  } else if (mode === "live") {
    setPill(badge, "LIVE MODE", "mode-live");
    provenance.className = "banner banner-live";
    text("provenance-title", !statusCurrent() ? "Last reported mode: live" : "Live collection mode");
    text("provenance-detail", !statusCurrent() ? "The currently displayed snapshot is last known, not a current reading." : "Check individual measurement quality, freshness and system status below.");
  } else {
    setPill(badge, "Mode unknown", "mode-unknown");
    provenance.className = "banner banner-neutral";
    text("provenance-title", "Measurement mode not confirmed");
    text("provenance-detail", "No confirmed live or simulated service mode. Do not treat this display as current measurements.");
  }
  const connection = $("connection-badge");
  connection.className = "connection-badge " + (statusCurrent() ? "connected" : state.statusError ? "disconnected" : "");
  text("connection-label", statusCurrent() ? "Local service online" : state.statusError ? "Connection lost" : "Connecting");
  hidden("network-banner", !state.statusError);
  if (state.statusError) {
    text("network-title", state.status ? "Connection lost — last known snapshot" : "Cannot reach local service");
    text("network-detail", state.statusError + (state.lastStatusAt ? " Last successful response: " + timeText(state.lastStatusAt) + "." : " No measurements have been received."));
  }
  $("retry-status").disabled = state.statusPending;
  text("status-last-received", state.lastStatusAt ? timeText(state.lastStatusAt) : "Not yet connected");
  text("sample-cadence", finite(state.settings?.sampling?.interval_s) ? "Sampling: " + durationText(state.settings.sampling.interval_s) : "Sampling interval not loaded");
}

function currentSource(health) {
  // Older backends omit current; preserve their original freshness behavior, not a fictional check.
  if (!object(health) || !Object.hasOwn(health,"current")) return {kind:"legacy",fault:null,checked:null};
  const c=health.current;
  if (!object(c) || typeof c.usable!=="boolean" || !Object.hasOwn(c,"fault_code") ||
      !(c.fault_code===null || typeof c.fault_code==="string" && c.fault_code.length>0) ||
      !Object.hasOwn(c,"checked_at_ms") || !(c.checked_at_ms===null || timestamp(c.checked_at_ms))) {
    return {kind:"unconfirmed",fault:null,checked:null};
  }
  if (!c.usable) return {kind:"unusable",fault:c.fault_code,checked:c.checked_at_ms};
  // Contradictory status must not silently pass as fresh or make raw history current.
  if (c.fault_code!==null || !timestamp(c.checked_at_ms)) return {kind:"unconfirmed",fault:c.fault_code,checked:c.checked_at_ms};
  return {kind:"usable",fault:null,checked:c.checked_at_ms};
}
function greenSourceConflict(status) {
  const healths=Array.isArray(status?.health?.sensors)?status.health.sensors:[];
  const sensors=Array.isArray(status?.sensors)?status.sensors:[];
  return SENSOR_IDS.some(id=>{
    const h=healths.find(x=>x?.sensor_id===id),c=currentSource(h);
    if(c.kind==="legacy")return false;
    if(c.kind!=="usable")return true;
    const sample=sensors.find(x=>x?.sensor_id===id),readings=Array.isArray(sample?.measurements)?sample.measurements:[];
    return !["temperature_c","humidity_pct"].every(metric=>readings.some(m=>m?.metric===metric&&m.unit===METRICS[metric].unit&&m.quality==="valid"&&finite(m.value))) ||
      h.freshness!=="fresh" || h.last_valid_at_ms!==sample?.captured_at_ms || c.checked>status.server_time_ms || !timestamp(sample?.captured_at_ms) || sample.captured_at_ms>status.server_time_ms;
  });
}
function sensorClockUncertain(status) {
  return Array.isArray(status?.health?.sensors)&&status.health.sensors.some(h=>currentSource(h).fault==="clock_uncertain");
}
function renderVentilation() {
  const decision = state.status?.ventilation;
  const sourceConflict=decision?.desired_level==="green"&&greenSourceConflict(state.status);
  const valid = object(decision) && typeof decision.decision_id === "string" &&
    DECISION_LEVELS.has(decision.desired_level) && DECISION_QUALITIES.has(decision.quality) &&
    timestamp(decision.computed_at_ms) && knownMode() !== null &&
    !(decision.desired_level === "green" && decision.quality !== "fresh") && !sourceConflict;
  const current = Boolean(valid && statusCurrent());
  const desired = valid ? decision.desired_level : null;
  const quality = valid ? decision.quality : null;
  const card = $("ventilation-card");
  card.dataset.level = current ? desired : "unknown";
  const traffic = card.querySelector(".traffic-light");
  if (current) traffic.dataset.desired = desired;
  else traffic.removeAttribute("data-desired");
  traffic.setAttribute("aria-label", tr(current ? "Desired ventilation level: " + desired + "; not physical LED observation" : "No current desired LED level available"));
  const titles = { green: "Within configured thresholds", yellow: "Ventilation caution", red: "Ventilate now" };
  const qualityLabels = { fresh: "Fresh inputs", degraded: "Degraded inputs", stale: "Stale inputs", unavailable: "Inputs unavailable" };
  const qualityTone = quality === "fresh" ? "good" : quality === "degraded" || quality === "stale" || quality === "unavailable" ? "warn" : "neutral";
  if (current) {
    text("recommendation-title", titles[desired]);
    setPill($("decision-quality"), qualityLabels[quality], qualityTone);
    if (quality === "stale" || quality === "unavailable") {
      text("recommendation-description", "Caution fallback: fresh, usable readings are not available. Check both sensors and system health.");
    } else if (quality === "degraded") {
      text("recommendation-description", "Some inputs are missing, stale or disagreeing. The backend reports this recommendation with degraded confidence.");
    } else if (desired === "green") {
      text("recommendation-description", "The latest temperature and humidity inputs are within the configured thresholds.");
    } else {
      text("recommendation-description", "The backend recommends action based on the configured temperature and humidity policy.");
    }
  } else if (valid) {
    text("recommendation-title", "Last recommendation: " + titles[desired]);
    text("recommendation-description", "The local service could not be refreshed. This is not a current ventilation recommendation.");
    setPill($("decision-quality"), "Last known · not current", "warn");
  } else {
    text("recommendation-title", state.status ? "Recommendation unavailable" : "Waiting for readings");
    text("recommendation-description", sourceConflict ? "The reported green recommendation conflicts with the current source status. No green level is shown; check system health." : state.status ? "No usable current recommendation was reported. Check system status." : "The local service will calculate a recommendation from sensor measurements.");
    setPill($("decision-quality"), "Unavailable", "neutral");
  }
  const reasons = $("recommendation-reasons");
  reasons.replaceChildren();
  if (valid && Array.isArray(decision.reasons)) {
    for (const reason of decision.reasons) {
      if (typeof reason?.message === "string" && reason.message.trim()) {
        const item = element("li", "", reason.message);
        // Add only actual reviewed reason metadata; unknown fields or values are not invented.
        const sources = Array.isArray(reason.sensor_ids) ? reason.sensor_ids.filter((id) => SENSOR_IDS.includes(id)).map((id) => SENSOR_LABEL[id]) : [];
        const metric = METRICS[reason.metric];
        const facts = [...sources, ...(metric ? [tr(metric.label)] : [])];
        if (metric && finite(reason.value) && finite(reason.threshold)) {
          const label = reason.code === "sensor_disagreement" ? ["Difference", "Tolerance"] : ["Value", "Threshold"];
          facts.push(tr(label[0]) + " " + metricValue(reason.value, metric.unit, 2), tr(label[1]) + " " + metricValue(reason.threshold, metric.unit, 2));
        }
        if (facts.length) item.append(element("span", "reason-context", facts.join(" · ")));
        reasons.append(item);
      }
    }
  }
  text("decision-time", valid ? "Computed " + timeText(decision.computed_at_ms) + " · Decision " + decision.decision_id.slice(0, 8) : "No confirmed decision received.");
  $("decision-time").title = tr(valid ? "Decision ID: " + decision.decision_id : "");
  renderLed(valid ? decision : null, current);
}

function renderLed(decision, current) {
  const led = state.status?.led;
  const mode = knownMode();
  const status = led?.write_status;
  const match = decision && typeof led?.decision_id === "string" && led.decision_id === decision.decision_id;
  let label = "Unknown", tone = "neutral", message = "No result received";
  if (!object(led) || !decision || !mode) {
    message = "No confirmed command result";
  } else if (!match) {
    label = "Pending / older";
    tone = "warn";
    message = "No result for the latest decision; prior command not shown as applied.";
  } else if (status === "simulated" && mode === "mock") {
    label = "Simulated";
    message = "Simulated command completed; no real GPIO access.";
  } else if (status === "ok" && mode === "live") {
    label = "Command sent";
    tone = "good";
    message = "GPIO write completed; physical light is not verified.";
  } else if (status === "pending") {
    label = "Pending"; tone = "warn"; message = "Command is in progress.";
  } else if (status === "error") {
    label = "Command failed"; tone = "bad";
    message = errorLabel(led.error_code) || "LED command returned an error.";
  } else if (status === "not_attempted") {
    label = "Not attempted";
    message = errorLabel(led.error_code) || "No command dispatched.";
  } else {
    message = "Command result or mode could not be confirmed.";
  }
  if (!current && object(led)) {
    label = "Last known";
    tone = "neutral";
    message = "Last reported: " + message;
  }
  setPill($("led-tag"), label, tone);
  text("led-state", message);
  $("led-state").title = tr(typeof led?.decision_id === "string" ? "Command decision ID: " + led.decision_id : "");
  const timePrefix = timestamp(led?.last_write_at_ms) ? "Command attempt completed " + timeText(led.last_write_at_ms) + ". " : "";
  text("led-detail", timePrefix + "Physical illumination not independently verified.");
}

function measurementState(sample, measurement, health) {
  const valid = measurement?.quality === "valid" && finite(measurement.value);
  if (!valid) return { state: "bad", label: measurement?.quality === "invalid" ? "Invalid reading" : "Unavailable" };
  if (!statusCurrent() || !knownMode()) return { state: "stale", label: "Last known · not current" };
  const current=currentSource(health);
  if (current.kind==="unusable" || current.kind==="unconfirmed") return {state:"stale",label:"Last known · source not usable"};
  const capture = sample?.captured_at_ms, server = state.status?.server_time_ms;
  const staleLimit = state.settings?.sampling?.stale_after_s;
  if (!timestamp(capture) || !timestamp(server) || capture > server || (current.kind==="usable"&&current.checked>server) ||
      health?.freshness !== "fresh" || health?.last_valid_at_ms !== capture ||
      (finite(staleLimit) && server - capture > staleLimit * 1000)) {
    return { state: "stale", label: "Stale / freshness unconfirmed" };
  }
  return { state: "good", label: "Valid · fresh" };
}

function renderSensors() {
  const grid = $("sensor-grid");
  grid.replaceChildren();
  const sensors = Array.isArray(state.status?.sensors) ? state.status.sensors : [];
  const healths = Array.isArray(state.status?.health?.sensors) ? state.status.health.sensors : [];
  for (const sensorId of SENSOR_IDS) {
    const sample = sensors.find((item) => item?.sensor_id === sensorId);
    const health = healths.find((item) => item?.sensor_id === sensorId);
    const current=currentSource(health);
    const panel = element("article", "sensor-panel");
    panel.dataset.sensorId = sensorId;
    panel.dataset.currentSource=current.kind;
    const head = element("div", "sensor-head");
    const name = element("h3", "sensor-name");
    name.append(element("span", "series-marker " + sensorId), document.createTextNode(SENSOR_LABEL[sensorId]));
    const badge = element("span", "pill neutral", "No attempt yet");
    const measurements = Array.isArray(sample?.measurements) ? sample.measurements : [];
    const metrics = element("dl", "sensor-metrics");
    const states = [];
    for (const metric of SENSOR_METRICS[sensorId]) {
      const expected = METRICS[metric];
      const measurement = measurements.find((m) => m?.metric === metric && m.unit === expected.unit);
      const readState = measurementState(sample, measurement, health);
      states.push(readState.state);
      const row = element("div", "metric-reading" + (metric === "temperature_c" ? " primary-reading" : ""));
      row.dataset.metric = metric; row.dataset.state = readState.state;
      const dt = element("dt", "", expected.label);
      const dd = element("dd");
      const value = measurement?.quality === "valid" && finite(measurement.value) ? measurement.value : null;
      const valueNode = element("span", "metric-value", numberText(value));
      if (finite(value)) valueNode.title = tr("Raw measured value: " + String(value) + " " + expected.unit);
      dd.append(valueNode, element("span", "metric-unit", expected.unit === "%" ? "% RH" : expected.unit));
      const quality = element("span", "metric-quality", readState.label);
      row.append(dt, dd, quality);
      metrics.append(row);
    }
    if (!state.status) setPill(badge, state.statusError ? "No connection" : "Waiting", "neutral");
    else if (!statusCurrent()) setPill(badge, "Last known", "warn");
    else if (current.kind==="unconfirmed") setPill(badge,"Source status unconfirmed","warn");
    else if (current.kind==="unusable"&&states.some(x=>x==="stale")) setPill(badge,"Last known · source unusable","warn");
    else if (current.kind==="unusable"&&sample?.status!=="error") setPill(badge,"Source unavailable","warn");
    else if (sample?.status === "error") setPill(badge, "Read failed", "bad");
    else if (sample?.status === "partial") setPill(badge, "Partial reading", "warn");
    else if (states.every((item) => item === "good")) setPill(badge, "Fresh", "good");
    else if (sample) setPill(badge, "Stale / unavailable", "warn");
    head.append(name, badge);
    const meta = element("div", "sensor-meta");
    if (current.kind==="legacy") {
      addUtcLine(meta,"Latest attempt",health?.last_attempt_at_ms ?? sample?.captured_at_ms);
      addUtcLine(meta,"Last valid attempt",health?.last_valid_at_ms);
    } else {
      addUtcLine(meta,"Displayed sample captured (UTC)",sample?.captured_at_ms);
      addUtcLine(meta,"Latest normalized attempt (UTC)",health?.last_attempt_at_ms);
      addUtcLine(meta,"Last valid capture (UTC)",health?.last_valid_at_ms);
      addUtcLine(meta,"Source checked (UTC)",current.checked);
    }
    const error = errorLabel(sample?.error_code);
    if (error) meta.append(element("p","sensor-error",tr(current.kind==="legacy"?"Sample error":"Displayed sample error")+": "+tr(error)));
    panel.append(head,metrics);
    if (current.kind==="unusable" || current.kind==="unconfirmed") {
      const note=element("div","source-notice");
      const retained=states.some(x=>x==="stale");
      note.append(element("strong","",current.kind==="unconfirmed"?"Current source status is unconfirmed":retained?"Current source unusable. Numbers are last known.":"No usable current source reading."));
      const fault=errorLabel(current.fault);
      if(fault)note.append(element("span","",tr("Current source fault")+": "+tr(fault)));
      if(current.fault==="clock_uncertain") note.append(element("span","","Local clock continuity is uncertain; displayed timestamps are the original reported values, not corrected UTC."));
      panel.append(note);
    }
    panel.append(meta);
    grid.append(panel);
  }
}

function weatherCondition(value) {
  if (!Number.isInteger(value)) return "Conditions unavailable";
  const descriptions = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Rime fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snowfall", 73: "Snowfall", 75: "Heavy snowfall", 77: "Snow grains",
    80: "Light rain showers", 81: "Rain showers", 82: "Heavy rain showers", 85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm with heavy hail",
  };
  return descriptions[value] ?? "Unknown conditions (code " + value + ")";
}
function weatherIcon(code) {
  const icon = svgEl("svg", { viewBox: "0 0 32 32", "aria-hidden": "true", focusable: "false" });
  const path = (d) => svgEl("path", { d });
  const cloud = "M8 22a5.5 5.5 0 1 1 1-10.9 7 7 0 0 1 13.4 2.4A4.3 4.3 0 1 1 23.5 22Z";
  const rays = "M16 3v3m0 20v3M3 16h3m20 0h3M7 7l2 2m14 14 2 2M25 7l-2 2M9 23l-2 2";
  if (code === 0 || code === 1) {
    icon.append(svgEl("circle", { cx: 16, cy: 16, r: 6 }), path(rays));
  } else if (code === 2) {
    icon.append(svgEl("circle", { cx: 11, cy: 11, r: 4.5 }), path("M11 3v2M3 11h2M5.5 5.5 7 7m9-1 1.5-1.5"), path("M12 25a4.5 4.5 0 1 1 .6-9 6 6 0 0 1 10.8 2.1A3.5 3.5 0 1 1 26 25Z"));
  } else if ([45, 48].includes(code)) {
    icon.append(path("M6 9h20M3 14h24M7 19h22M3 24h21"));
  } else if ([3, 51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 71, 73, 75, 77, 80, 81, 82, 85, 86, 95, 96, 99].includes(code)) {
    icon.append(path(cloud));
    if ([71, 73, 75, 77, 85, 86].includes(code)) icon.append(path("M9 25v4m-2-2h4m10-2v4m-2-2h4"));
    else if ([95, 96, 99].includes(code)) icon.append(path("M16 22l-3 5h4l-2 4"));
    else if (code !== 3) icon.append(path("M10 25l-2 4m9-4-2 4m9-4-2 4"));
  } else {
    icon.append(path("M11 12h10M11 20h10"));
  }
  return icon;
}
function renderWeather() {
  const weather = state.status?.weather;
  const body = $("weather-content");
  body.replaceChildren();
  const clockError=weather?.error_code==="clock_error";
  const weatherStatus=clockError?(object(weather?.values)?"stale":"unavailable"):weather?.status;
  const label = {
    disabled: "Disabled", unconfigured: "Not configured", unavailable: "Unavailable", fresh: "Fresh model data", stale: "Stale weather",
  }[weatherStatus] || "Unknown";
  const tone = weatherStatus === "fresh" ? "good" : weatherStatus === "stale" || weatherStatus === "unavailable" ? "warn" : "neutral";
  setPill($("weather-badge"), !statusCurrent() && state.status ? "Last known" : label, !statusCurrent() ? "neutral" : tone);
  if (!object(weather?.values)) {
    const messages = {
      disabled: "Weather is disabled.", unconfigured: "Weather location is not configured.",
      unavailable: "No usable weather snapshot yet.",
    };
    body.append(element("p", "muted", messages[weatherStatus] || "Waiting for weather status."));
  } else {
    const values = weather.values;
    const top = element("div", "weather-heading-data");
    const glyph = element("div", "weather-glyph");
    glyph.append(weatherIcon(values.weather_code));
    glyph.setAttribute("aria-hidden", "true");
    const copy = element("div");
    copy.append(element("div", "weather-temp", finite(values.temperature_c) ? numberText(values.temperature_c) + "°C" : "Unavailable"),
      element("div", "weather-condition", weatherCondition(values.weather_code)));
    top.append(glyph, copy);
    body.append(top);
    const tiles = element("div", "weather-tiles");
    for (const [labelText, value, unit] of [
      ["Feels like", values.apparent_temperature_c, "°C"], ["Humidity", values.humidity_pct, "% RH"],
      ["Wind", values.wind_speed_kmh, "km/h"], ["Recent precipitation", values.precipitation_mm, "mm"],
    ]) {
      const tile = element("div", "weather-reading");
      tile.append(element("span", "", labelText), element("strong", "", metricValue(value, unit)));
      tiles.append(tile);
    }
    body.append(tiles);
    const meta = element("div", "weather-meta");
    addUtcLine(meta, "Model valid time", weather.observed_at_ms);
    addUtcLine(meta, "Fetched", weather.fetched_at_ms);
    body.append(meta);
  }
  const warning = errorLabel(weather?.error_code);
  if (warning) body.append(element("div", "inline-warning", warning + (weather?.values ? " · last validated snapshot retained." : ".")));
  if (object(weather?.values) && (weatherStatus === "stale" || !statusCurrent())) body.append(element("p", "text-small muted", "Last known modeled conditions — not current."));
  if (clockError) body.append(element("p","text-small muted","Weather clock continuity is uncertain. Retained model data is not current until the service confirms new usable data."));
  if (object(weather?.values)) body.append(element("p", "text-small muted", "Precipitation is for the preceding provider interval, not a daily total. Conditions are modeled, not a room sensor."));
}
function renderHealth() {
  const target = $("health-content");
  target.replaceChildren();
  const health = state.status?.health;
  const statusLabels = {
    starting: "Starting", running: "Running", ok: "OK", degraded: "Degraded", error: "Error", stopped: "Stopped",
    disabled: "Disabled", unconfigured: "Not configured", connecting: "Connecting", connected: "Connected", disconnected: "Disconnected",
  };
  const titleMap = { collector: "Data collector", storage: "History storage", mqtt: "School MQTT" };
  for (const key of ["collector", "storage", "mqtt"]) {
    const data = health?.[key];
    const item = element("div", "health-item");
    const row = element("div", "health-row");
    const badge = element("span", "pill neutral");
    const subtype = data?.status;
    const tone = ["running", "ok", "connected"].includes(subtype) ? "good" :
      subtype === "error" ? "bad" : ["degraded", "disconnected", "connecting"].includes(subtype) ? "warn" : "neutral";
    const label = statusLabels[subtype] || "Unknown";
    setPill(badge, !statusCurrent() && state.status ? "Last known: " + label : label, !statusCurrent() ? "neutral" : tone);
    row.append(element("strong", "", titleMap[key]), badge);
    item.append(row);
    const lines = element("div", "health-details");
    if (key === "collector") addLine(lines, "Last stored sample", timeText(data?.last_sample_at_ms));
    if (key === "storage") addLine(lines, "Last database write", timeText(data?.last_write_at_ms));
    if (key === "mqtt") {
      addLine(lines, "Last publish attempt", timeText(data?.last_attempt_at_ms));
      addLine(lines, "Last broker ACK", timeText(data?.last_ack_at_ms));
      addLine(lines, "Skipped readings (this process)", integerText(data?.skipped_count));
      lines.append(element("span", "text-small muted", "Connection or broker ACK does not prove teacher receipt."));
    }
    const error = errorLabel(data?.last_error_code);
    if (error) lines.append(element("span", "text-small health-error", error));
    item.append(lines);
    target.append(item);
  }
}

/* Bounded chart response and drawing. The API, not the browser, computes statistics. */
function validateStats(stats) {
  if (!object(stats) || !Number.isSafeInteger(stats.count) || stats.count < 0) return false;
  if (stats.count === 0) return stats.min === null && stats.max === null && stats.mean === null;
  return finite(stats.min) && finite(stats.max) && finite(stats.mean) &&
    stats.min <= stats.max && stats.mean >= stats.min - 1e-8 && stats.mean <= stats.max + 1e-8;
}
const nonnegativeCount=n=>Number.isSafeInteger(n)&&n>=0;
function timeQualityInfo(data) {
  if(!object(data)||!Object.hasOwn(data,"time_quality"))return {kind:"legacy",series:[]};
  const t=data.time_quality;
  if(!object(t)||typeof t.policy!=="string")return {kind:"invalid",series:[]};
  if(t.policy!=="local-time-v2")return {kind:"unknown",series:[]};
  if(!Array.isArray(data.series)||!Array.isArray(t.series)||t.series.length!==data.series.length)return {kind:"invalid",series:[]};
  const used=new Set();
  for(const q of t.series){
    const series=data.series.find(x=>x?.sensor_id===q?.sensor_id);
    if(!object(q)||!series||used.has(q.sensor_id)||!Array.isArray(series.points)||!nonnegativeCount(q.quarantined_count)||!nonnegativeCount(q.legacy_or_imported_count)||
       !Array.isArray(q.quarantined_per_bucket)||!Array.isArray(q.legacy_or_imported_per_bucket)||q.quarantined_per_bucket.length!==series.points.length||q.legacy_or_imported_per_bucket.length!==series.points.length)return {kind:"invalid",series:[]};
    let excluded=0,included=0;
    for(let i=0;i<series.points.length;i++){const a=q.quarantined_per_bucket[i],b=q.legacy_or_imported_per_bucket[i];if(!nonnegativeCount(a)||!nonnegativeCount(b)||!nonnegativeCount(series.points[i]?.count)||b>series.points[i].count)return {kind:"invalid",series:[]};excluded+=a;included+=b;if(!nonnegativeCount(excluded)||!nonnegativeCount(included))return {kind:"invalid",series:[]}}
    if(excluded!==q.quarantined_count||included!==q.legacy_or_imported_count||!nonnegativeCount(series.summary?.count)||included>series.summary.count)return {kind:"invalid",series:[]};used.add(q.sensor_id);
  }
  return {kind:"known",series:t.series};
}
function qualityFor(data,sensorId){const info=timeQualityInfo(data);return info.kind==="known"?info.series.find(x=>x.sensor_id===sensorId):null;}
function qualityCounts(q,index=null){return {excluded:index===null?q.quarantined_count:q.quarantined_per_bucket[index],included:index===null?q.legacy_or_imported_count:q.legacy_or_imported_per_bucket[index]};}
function qualityCountText(q,index=null){const {excluded,included}=qualityCounts(q,index);return tr("Excluded (clock)")+": "+integerText(excluded)+" · "+tr("Included legacy/imported")+": "+integerText(included);}
function validateHistory(body, selection, from, to) {
  if (!modeOf(body.mode) || body.metric !== selection.metric || body.unit !== METRICS[selection.metric].unit ||
      body.from_ms !== from || body.to_ms !== to || !Number.isSafeInteger(body.bucket_ms) || body.bucket_ms < 1000 ||
      !Array.isArray(body.series) || body.series.length !== selection.sensorIds.length) return false;
  const bucketCount = Math.ceil((to - from) / body.bucket_ms);
  if (bucketCount < 1 || bucketCount > 1000) return false;
  const seen = new Set();
  for (const series of body.series) {
    if (!object(series) || seen.has(series.sensor_id) || !selection.sensorIds.includes(series.sensor_id) ||
        !validateStats(series.summary) || !Array.isArray(series.points) || series.points.length !== bucketCount) return false;
    seen.add(series.sensor_id);
    let total = 0;
    for (let index = 0; index < series.points.length; index += 1) {
      const point = series.points[index], start = from + index * body.bucket_ms;
      if (!validateStats(point) || point.start_ms !== start || point.end_ms !== Math.min(to, start + body.bucket_ms)) return false;
      total += point.count;
      if(!nonnegativeCount(total))return false;
    }
    if (total !== series.summary.count) return false;
  }
  const timeQuality=timeQualityInfo(body);
  return seen.size === selection.sensorIds.length&&["known","legacy"].includes(timeQuality.kind);
}
function currentHistoryKey() {
  return [state.metric, state.period, ...state.sensorSelection].join(":");
}
function historyUsable() {
  if (!state.history || state.historyKey !== currentHistoryKey()) return false;
  const statusMode = knownMode();
  return statusMode === null || state.history.mode === statusMode;
}
function chartTickTime(value, interval) {
  if (!timestamp(value)) return "—";
  const opts = interval <= 86_400_000 ? { hour: "2-digit", minute: "2-digit" } : { month: "short", day: "numeric" };
  return new Intl.DateTimeFormat(formatLocale(), opts).format(new Date(value));
}
function bucketDescription(data, index) {
  const reference = data.series[0]?.points[index];
  if (!reference) return "";
  return periodText(reference.start_ms, reference.end_ms);
}
const SVG_NS = "http://www.w3.org/2000/svg";
function svgEl(tag, attrs = {}, content = null) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, key === "aria-label" ? tr(value) : String(value));
  if (content !== null) node.textContent = tr(content);
  return node;
}
function svgMarker(parent, sensor, x, y, radius = 3.2) {
  const color = SERIES_COLORS[sensor];
  const attrs = { fill: "#fff", stroke: color, "stroke-width": 1.8 };
  parent.append(sensor === "bme280"
    ? svgEl("rect", { x: x - radius, y: y - radius, width: radius * 2, height: radius * 2, rx: 1.2, ...attrs })
    : svgEl("circle", { cx: x, cy: y, r: radius, ...attrs }));
}

function drawChart(container, selectionPanel, data, kind) {
  const width = Math.floor(container.clientWidth);
  if (width < 50) return; // Hidden section is rendered after navigation.
  const hadFocus = container.contains(document.activeElement);
  const oldIndex = Number(container.dataset.selectedIndex);
  container.replaceChildren();
  selectionPanel.replaceChildren();
  if (!data) {
    empty(container, state.historyPending ? "Loading recorded measurements…" :
      state.historyError ? "Measurement history unavailable." : "No recorded history received.");
    return;
  }
  const info=timeQualityInfo(data);if(info.kind==="unknown"||info.kind==="invalid"){empty(container,"Timestamp policy unrecognized. Numeric history is hidden.");return;}
  const values = data.series.flatMap((series) => series.points.flatMap((point) => point.count > 0 ? [point.min, point.max] : []));
  const quality=timeQualityInfo(data);
  if (values.length === 0) {
    const excluded=quality.kind==="known"&&quality.series.some(q=>q.quarantined_count>0);
    empty(container, excluded?"No eligible readings in this interval after clock exclusions.":"No valid readings in this selected interval.");
    selectionPanel.textContent = tr(excluded?"Clock-quarantined values were excluded; no numeric values have been fabricated.":"The selected sensor series report no valid samples. No values have been fabricated.");
    return;
  }
  const height = width < 500 ? 238 : kind === "preview" ? 260 : 308;
  const margin = { left: width < 400 ? 41 : 50, top: 16, right: 16, bottom: 36 };
  const plotW = width - margin.left - margin.right, plotH = height - margin.top - margin.bottom;
  const plotBottom = margin.top + plotH, plotRight = margin.left + plotW;
  const low = Math.min(...values), high = Math.max(...values);
  const padded = Math.max((high - low) * 0.10, data.metric === "pressure_hpa" ? 0.8 : 0.3);
  const yMin = low - padded, yMax = high + padded;
  const x = (ms) => margin.left + ((ms - data.from_ms) / (data.to_ms - data.from_ms)) * plotW;
  const y = (value) => margin.top + (1 - (value - yMin) / (yMax - yMin)) * plotH;
  const mid = (point) => point.start_ms + (point.end_ms - point.start_ms) / 2;

  const svg = svgEl("svg", {
    viewBox: "0 0 " + width + " " + height, role: "group", tabindex: "0",
    "aria-label": METRICS[data.metric].label + " chart in " + data.unit + ". Use arrows, Home or End to inspect time buckets.",
  });
  svg.append(svgEl("rect", { x: margin.left, y: margin.top, width: plotW, height: plotH, rx: 3, class: "chart-plot" }));
  if(quality.kind==="known")for(let index=0;index<data.series[0].points.length;index++){
    const point=data.series[0].points[index],excluded=quality.series.some(q=>q.quarantined_per_bucket[index]>0),legacy=quality.series.some(q=>q.legacy_or_imported_per_bucket[index]>0);
    if(excluded||legacy)svg.append(svgEl("rect",{x:x(point.start_ms),y:margin.top,width:Math.max(.5,x(point.end_ms)-x(point.start_ms)),height:plotH,class:excluded?"chart-clock-excluded":"chart-legacy-time","data-time-quality":excluded?"quarantine":"legacy","aria-hidden":"true"}));
  }
  const intervals = 4;
  // Use tick spacing, not the whole range: narrow real readings must not share rounded labels.
  const tickPrecision = (yMax - yMin) / intervals < 1 ? 1 : 0;
  for (let i = 0; i <= intervals; i += 1) {
    const value = yMin + (yMax - yMin) * i / intervals;
    const pos = y(value);
    svg.append(svgEl("line", { x1: margin.left, x2: plotRight, y1: pos, y2: pos, class: "chart-grid" }),
      svgEl("text", { x: margin.left - 7, y: pos, class: "chart-label", "text-anchor": "end", "dominant-baseline": "middle" }, numberText(value, tickPrecision)));
  }
  const ticks = width < 450 ? 3 : 5;
  for (let i = 0; i < ticks; i += 1) {
    const progress = i / (ticks - 1);
    const pos = margin.left + progress * plotW;
    const time = Math.round(data.from_ms + progress * (data.to_ms - data.from_ms));
    svg.append(svgEl("line", { x1: pos, x2: pos, y1: margin.top, y2: plotBottom, class: "chart-grid" }),
      svgEl("text", { x: pos, y: plotBottom + 18, class: "chart-label", "text-anchor": i === 0 ? "start" : i === ticks - 1 ? "end" : "middle" }, chartTickTime(time, data.to_ms - data.from_ms)));
  }
  svg.append(svgEl("line", { x1: margin.left, x2: plotRight, y1: plotBottom, y2: plotBottom, class: "chart-axis" }),
    svgEl("text", { x: margin.left + 2, y: 11, class: "chart-label" }, data.unit));
  for (const series of data.series) {
    const color = SERIES_COLORS[series.sensor_id];
    const parts = [];
    let prior = false;
    let validCount = 0;
    for (const point of series.points) {
      if (!point.count) { prior = false; continue; }
      const xx = x(mid(point)), yy = y(point.mean);
      parts.push((prior ? "L " : "M ") + xx.toFixed(2) + " " + yy.toFixed(2));
      prior = true;
      validCount += 1;
      if (point.min !== point.max && series.points.length <= 180) {
        svg.append(svgEl("line", { x1: xx, x2: xx, y1: y(point.min), y2: y(point.max), stroke: color, class: "chart-whisker" }));
      }
    }
    const attrs = { d: parts.join(" "), stroke: color, class: "chart-line", "data-sensor": series.sensor_id };
    if (series.sensor_id === "bme280") attrs["stroke-dasharray"] = "6 4";
    if (parts.length) svg.append(svgEl("path", attrs));
    // Draw single/isolated valid points even when a gap makes the line segment zero length.
    series.points.forEach((point, index) => {
      if (!point.count) return;
      const isolated = !series.points[index - 1]?.count && !series.points[index + 1]?.count;
      if (isolated || validCount <= 55) svgMarker(svg, series.sensor_id, x(mid(point)), y(point.mean), isolated ? 3.1 : 2.4);
    });
  }
  const focusGroup = svgEl("g", { "aria-hidden": "true", "pointer-events": "none" });
  svg.append(focusGroup);
  const reference = data.series[0].points;
  let selected = Number.isInteger(oldIndex) && oldIndex >= 0 ? Math.min(oldIndex, reference.length - 1) : reference.length - 1;
  function selectBucket(index) {
    selected = Math.max(0, Math.min(reference.length - 1, index));
    container.dataset.selectedIndex = String(selected);
    const point = reference[selected];
    const xx = x(mid(point));
    focusGroup.replaceChildren(svgEl("line", { x1: xx, x2: xx, y1: margin.top, y2: plotBottom, class: "chart-crosshair" }));
    const heading = element("strong", "", bucketDescription(data, selected));
    selectionPanel.replaceChildren(heading);
    for (const series of data.series) {
      const reading = series.points[selected];
      const line = element("div", "", SENSOR_LABEL[series.sensor_id] + " · " +
        (reading.count > 0
          ? "Mean " + metricValue(reading.mean, data.unit) + " · Min " + metricValue(reading.min, data.unit) + " · Max " + metricValue(reading.max, data.unit) + " · " + integerText(reading.count) + " valid"
          : "No valid readings (0)"));
      const q=quality.kind==="known"?quality.series.find(x=>x.sensor_id===series.sensor_id):null;if(q)line.append(element("span","bucket-quality",qualityCountText(q,selected)));
      selectionPanel.append(line);
      if (reading.count) svgMarker(focusGroup, series.sensor_id, xx, y(reading.mean), 4.1);
    }
  }
  function pointerSelect(event) {
    if (event.type === "pointermove" && event.pointerType !== "mouse") return;
    const rect = svg.getBoundingClientRect();
    const localX = (event.clientX - rect.left) * width / rect.width;
    if (localX < margin.left || localX > plotRight) return;
    const timestampAtPointer = data.from_ms + (localX - margin.left) / plotW * (data.to_ms - data.from_ms);
    const index = Math.min(reference.length - 1, Math.floor((timestampAtPointer - data.from_ms) / data.bucket_ms));
    if (index !== selected) selectBucket(index);
  }
  svg.addEventListener("pointermove", pointerSelect);
  svg.addEventListener("pointerdown", pointerSelect);
  svg.addEventListener("keydown", (event) => {
    const keys = { ArrowLeft: selected - 1, ArrowRight: selected + 1, Home: 0, End: reference.length - 1 };
    if (Object.hasOwn(keys, event.key)) { event.preventDefault(); selectBucket(keys[event.key]); }
  });
  container.append(svg);
  selectBucket(selected);
  if (hadFocus) svg.focus({ preventScroll: true });
}

function renderHistoryQuality(prefix,data) {
  const panel=$(prefix+"-time-quality");panel.replaceChildren();panel.hidden=!data;
  if(!data)return;
  const info=timeQualityInfo(data);
  if(info.kind==="legacy"){
    panel.className="time-quality-notice notice-caution";
    panel.append(element("strong","","Timestamp provenance not supplied"),element("p","","This older service does not report local timestamp provenance. The server aggregates are shown without independent time validation."));return;
  }
  if(info.kind!=="known"){panel.className="time-quality-notice notice-caution";panel.append(element("strong","","Timestamp policy unrecognized. Numeric history is hidden."));return;}
  const flagged=info.series.some(q=>q.quarantined_count>0||q.legacy_or_imported_count>0);
  panel.className="time-quality-notice"+(flagged?" notice-caution":"");panel.append(element("strong","","Timestamp provenance"));
  for(const series of data.series){const q=info.series.find(x=>x.sensor_id===series.sensor_id);const row=element("div","time-quality-row");row.append(element("b","",SENSOR_LABEL[series.sensor_id]),element("span","",qualityCountText(q)));panel.append(row)}
  if(flagged)panel.append(element("p","","Clock-quarantined values are excluded from numeric statistics; legacy/imported readings remain included with unverified timestamp provenance. Missing buckets remain gaps."),element("p","time-quality-legend","Amber bands: clock exclusions · Violet bands: included legacy/imported time without exclusions."));
  else panel.append(element("p","","Local time checks reported; this is not proof of UTC synchronization."));
}
function renderHistoryMeta(prefix, data) {
  const provenance = $(prefix + "-provenance");
  const period = $(prefix + "-period");
  const message = $(prefix + "-message");
  provenance.replaceChildren();
  renderHistoryQuality(prefix,data);
  if (data) {
    period.textContent = tr(METRICS[data.metric].label + " · " + periodText(data.from_ms, data.to_ms));
    const badge = element("span");
    setPill(badge, data.mode === "mock" ? "SIMULATED HISTORY" : "LIVE MODE HISTORY", data.mode === "mock" ? "warn" : "neutral");
    const bucket = element("span", "", durationText(data.bucket_ms / 1000) + " buckets · valid-sample means");
    provenance.append(badge, bucket);
    for (const series of data.series) {
      const legend = element("span", "legend-item");
      legend.append(element("span", "legend-line " + series.sensor_id), document.createTextNode(SENSOR_LABEL[series.sensor_id]));
      provenance.append(legend);
    }
    if (state.historyError) message.textContent = tr("History refresh failed. Showing the last received interval (" + timeText(state.historyLastAt) + "), not updated data.");
    else if (!statusCurrent()) message.textContent = tr("Local status not current. History reflects the last successful history response.");
    else if (state.historyPending) message.textContent = tr("Refreshing recorded history…");
    else if (data.series.every((series) => series.summary.count === 0)) message.textContent = tr("No valid samples were recorded in the selected interval.");
    else message.textContent = tr("Loaded " + timeText(state.historyLastAt) + ". Missing intervals remain visible as gaps.");
  } else {
    period.textContent = tr(METRICS[state.metric].label + " · " + PERIOD_LABELS[state.period]);
    message.textContent = tr(state.historyPending ? "Loading history from the local service…" : state.historyError || "Waiting for recorded history.");
  }
}
function renderStats(data) {
  const target = $("period-stats");
  target.replaceChildren();
  if (!data||!["known","legacy"].includes(timeQualityInfo(data).kind)) {
    target.append(element("div", "empty-state compact-empty", state.historyPending ? "Loading statistics…" : "No statistics for the selected interval."));
    text("stats-copy", "Statistics require a successful recorded-history response.");
    return;
  }
  text("stats-copy", "Server-computed whole-period summary · " + (data.mode === "mock" ? "SIMULATED DATA · " : "") + periodText(data.from_ms, data.to_ms));
  for (const series of data.series) {
    const panel = element("article", "stats-panel");
    panel.dataset.sensorId = series.sensor_id;
    const heading = element("h3", "sensor-name");
    heading.append(element("span", "series-marker " + series.sensor_id), document.createTextNode(SENSOR_LABEL[series.sensor_id]));
    const stats = element("dl");
    for (const [label, field] of [["Mean", "mean"], ["Minimum", "min"], ["Maximum", "max"], ["Valid samples", "count"]]) {
      const cell = element("div");
      cell.dataset.summary = field;
      const value = series.summary[field];
      const valEl = element("dd", "", field === "count" ? integerText(value) : numberText(value, 2));
      if (field !== "count" && finite(value)) {
        valEl.title = tr("Authoritative summary: " + String(value) + " " + data.unit);
        valEl.append(element("span", "summary-unit", data.unit));
      }
      cell.append(element("dt", "", label), valEl);
      stats.append(cell);
    }
    panel.append(heading, stats);
    const q=qualityFor(data,series.sensor_id);if(q)panel.append(element("p","stats-time-quality",qualityCountText(q)));
    target.append(panel);
  }
}
function renderHistory(redraw = true) {
  const data = historyUsable() ? state.history : null;
  for (const prefix of ["preview", "history"]) renderHistoryMeta(prefix, data);
  if (!redraw) return;
  renderStats(data);
  requestAnimationFrame(() => {
    const latest = historyUsable() ? state.history : null;
    drawChart($("preview-chart"), $("preview-selection"), latest, "preview");
    drawChart($("history-chart"), $("history-selection"), latest, "full");
  });
}
function scheduleHistory() {
  clearTimeout(state.historyTimer);
  if (document.visibilityState === "visible" && state.view !== "settings") {
    state.historyTimer = setTimeout(() => refreshHistory(), HISTORY_POLL_MS);
  }
}
async function refreshHistory() {
  clearTimeout(state.historyTimer);
  if (state.view === "settings" || document.visibilityState === "hidden") return;
  state.historyController?.abort();
  const controller = new AbortController();
  state.historyController = controller;
  const generation = ++state.historyGeneration;
  const selection = { metric: state.metric, period: state.period, sensorIds: [...state.sensorSelection] };
  const key = currentHistoryKey();
  // Prefer the latest coherent server time, not the viewer clock. Include the latest exact-ms capture.
  const serverNow = state.status?.server_time_ms;
  const to = Math.min(Math.max(1, (timestamp(serverNow) ? serverNow : Date.now()) + 1), 8_640_000_000_000_000);
  const from = Math.max(0, to - PERIODS[selection.period]);
  const params = new URLSearchParams({ metric: selection.metric, from_ms: String(from), to_ms: String(to),
    sensor_ids: selection.sensorIds.join(","), bucket_ms: "auto" });
  if (state.historyKey !== key) { state.history = null; state.historyLastAt = null; }
  state.historyPending = true; state.historyError = null;
  $("refresh-history").disabled = true;
  renderHistory();
  try {
    const reply = await request("/api/v1/history?" + params, {}, controller.signal);
    if (generation !== state.historyGeneration) return;
    const tq=timeQualityInfo(reply);
    if(tq.kind==="unknown"||tq.kind==="invalid"){
      state.history=null;state.historyKey=null;state.historyLastAt=null;
      state.historyError=tq.kind==="unknown"?"Timestamp policy unrecognized. Numeric history is hidden.":"Timestamp provenance metadata is inconsistent. Numeric history is hidden.";
      return;
    }
    if (!validateHistory(reply, selection, from, to)) throw new Error("History response does not match the reviewed API contract.");
    if (knownMode() && knownMode() !== reply.mode) {
      state.historyError = "History mode differs from current service mode. Inconsistent history was not displayed.";
      return;
    }
    state.history = reply; state.historyKey = key; state.historyLastAt = Date.now();
  } catch (error) {
    if (generation !== state.historyGeneration || controller.signal.aborted) return;
    state.historyError = failureMessage(error);
    // During a known clock alarm, a retained pre-alarm result may contain newly quarantined values.
    if(sensorClockUncertain(state.status)){
      state.history=null;state.historyKey=null;state.historyLastAt=null;
      state.historyError="History unavailable during uncertain clock state. Waiting for verified server aggregates.";
    }
  } finally {
    if (generation === state.historyGeneration) {
      state.historyPending = false;
      $("refresh-history").disabled = false;
      renderHistory();
      scheduleHistory();
    }
  }
}

function syncHistoryFilters() {
  const metric = $("metric-select").value;
  if (!Object.hasOwn(METRICS, metric)) return;
  const old = state.metric;
  state.metric = metric;
  const dht = document.querySelector('#sensor-controls input[value="dht22"]');
  const bme = document.querySelector('#sensor-controls input[value="bme280"]');
  if (metric === "pressure_hpa") {
    dht.checked = false; dht.disabled = true; dht.closest("label").hidden = true; bme.checked = true;
    hidden("sensor-filter-note", false);
    text("sensor-filter-note", "Pressure is measured by BME280 only.");
  } else {
    dht.disabled = false; dht.closest("label").hidden = false;
    hidden("sensor-filter-note", true);
    if (old === "pressure_hpa") { dht.checked = true; bme.checked = true; }
  }
  const selected = document.querySelector('#period-controls input:checked');
  if (selected && Object.hasOwn(PERIODS, selected.value)) state.period = selected.value;
  state.sensorSelection = METRICS[metric].sensors.filter((id) => document.querySelector('#sensor-controls input[value="' + id + '"]').checked);
  if (!state.sensorSelection.length) {
    bme.checked = true;
    state.sensorSelection = ["bme280"];
  }
  state.history = null; state.historyKey = null; state.historyLastAt = null;
  delete $("preview-chart").dataset.selectedIndex; delete $("history-chart").dataset.selectedIndex;
  refreshHistory();
}

/* Settings are revisioned, server-authorized and loopback-only for this MVP. */
function validateSettings(settings) {
  return Number.isSafeInteger(settings.revision) && settings.revision >= 0 && typeof settings.writes_enabled === "boolean" &&
    object(settings.ventilation) && SETTING_KEYS.every((key) => finite(settings.ventilation[key])) &&
    object(settings.sampling) && finite(settings.sampling.interval_s) && settings.sampling.interval_s > 0 &&
    finite(settings.sampling.stale_after_s) && settings.sampling.stale_after_s >= 2 * settings.sampling.interval_s;
}
function loopbackOrigin() {
  const host = location.hostname;
  return host === "localhost" || host === "127.0.0.1" || host === "[::1]" || host === "::1";
}
function settingsCanEdit() {
  return Boolean(state.settings?.writes_enabled && loopbackOrigin() && statusCurrent() && knownMode() && !state.settingsError);
}
function setSettingsFeedback(message = "", kind = "") {
  const node = $("settings-feedback");
  text("settings-feedback", message);
  node.dataset.kind = kind;
}
function clearFieldErrors() {
  for (const key of SETTING_KEYS) {
    $(key).removeAttribute("aria-invalid");
    text("error-" + key, "");
  }
}
function fieldErrors(errors) {
  clearFieldErrors();
  let first = null;
  for (const [key, message] of Object.entries(errors)) {
    if (!SETTING_KEYS.includes(key)) continue;
    const input = $(key);
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", "error-" + key);
    text("error-" + key, message);
    const section = input.closest("details");
    if (section) section.open = true;
    if (!first) first = input;
  }
  first?.focus();
}
function populateSettings() {
  clearFieldErrors();
  for (const key of SETTING_KEYS) $(key).value = finite(state.settings?.ventilation?.[key]) ? String(state.settings.ventilation[key]) : "";
  text("settings-revision", state.settings ? String(state.settings.revision) : "Not loaded");
  text("settings-interval", durationText(state.settings?.sampling?.interval_s));
  text("settings-stale", durationText(state.settings?.sampling?.stale_after_s));
  $("admin-token").value = "";
}
function renderSettingsAccess() {
  const canEdit = settingsCanEdit();
  const panel = $("settings-state");
  panel.className = "banner banner-neutral";
  if (state.settingsLoading && !state.settings) {
    text("settings-state-title", "Loading authoritative settings");
    text("settings-state-detail", "Configuration access remains read-only until confirmed.");
  } else if (state.settingsError) {
    panel.className = "banner banner-warning";
    text("settings-state-title", "Settings not refreshed");
    text("settings-state-detail", state.settingsError + " Any retained settings or draft are not confirmed current.");
  } else if (!state.settings) {
    text("settings-state-title", "Configuration unavailable");
    text("settings-state-detail", "Read-only until configuration is retrieved.");
  } else if (state.conflict) {
    panel.className = "banner banner-warning";
    text("settings-state-title", "Settings revision changed");
    text("settings-state-detail", "Your draft remains here. Review current saved settings before trying another change.");
  } else if (!canEdit) {
    text("settings-state-title", "Read-only dashboard");
    text("settings-state-detail", !loopbackOrigin()
      ? "LAN visitors can view settings. Editing is only available through approved loopback administration."
      : !state.settings.writes_enabled
        ? "Server settings writes are disabled for this connection."
        : "A current server connection and confirmed mode are required to edit.");
  } else {
    text("settings-state-title", "Local administration available");
    text("settings-state-detail", "The server enables writes on this loopback origin. Save requires an approved admin credential.");
  }
  $("edit-settings").disabled = !canEdit || state.settingsLoading || state.saving;
  $("reload-settings").disabled = state.settingsLoading || state.saving;
  for (const key of SETTING_KEYS) $(key).disabled = !state.editing || !canEdit || state.saving;
  hidden("settings-edit-actions", state.editing);
  hidden("settings-save-actions", !state.editing);
  hidden("discard-reload", !state.conflict);
  // Never prompt for or transmit a credential if the server or origin disallows writes.
  const token = $("admin-token");
  token.disabled = !state.editing || !canEdit || state.saving || state.conflict;
  token.closest(".auth-panel").hidden = !state.editing || !canEdit || state.conflict;
  if (!canEdit || state.conflict) token.value = "";
  $("save-settings").disabled = !state.editing || !canEdit || state.saving || state.conflict;
  text("save-settings", state.saving ? "Saving…" : "Save changes");
  $("cancel-settings").disabled = state.saving;
  $("discard-reload").disabled = state.settingsLoading || state.saving;
  // Loopback HTTP is the only MVP admin transport; do not suggest sending tokens over shared LAN.
  hidden("transport-warning", true);
}
async function loadSettings({ discardDraft = false } = {}) {
  if (state.settingsLoading || state.saving || (state.editing && !discardDraft)) return;
  if (discardDraft) {
    state.editing = false; state.conflict = false; $("admin-token").value = ""; clearFieldErrors();
  }
  state.settingsLoading = true; state.settingsError = null;
  if (!state.editing) setSettingsFeedback("");
  renderSettingsAccess();
  try {
    const reply = await request("/api/v1/settings");
    if (!validateSettings(reply)) throw new Error("Unrecognized settings contract.");
    state.settings = reply;
    populateSettings();
  } catch (error) {
    state.settingsError = failureMessage(error);
    if (!state.settings) populateSettings();
  } finally {
    state.settingsLoading = false;
    renderSettingsAccess();
    renderHeader();
    renderSensors();
  }
}
function startEditing() {
  if (!settingsCanEdit() || state.editing || state.settingsLoading) return;
  state.editing = true; state.conflict = false;
  populateSettings();
  setSettingsFeedback("Edit the thresholds, then enter your admin credential to save.", "");
  renderSettingsAccess();
  $("temperature_yellow_c").focus();
}
function cancelEditing() {
  if (state.saving) return;
  state.editing = false; state.conflict = false;
  populateSettings();
  setSettingsFeedback("Draft discarded. No settings request was made.");
  renderSettingsAccess();
  $("edit-settings").focus();
}
function collectDraft() {
  const values = {}, errors = {};
  for (const key of SETTING_KEYS) {
    const str = $(key).value.trim();
    const val = str === "" ? NaN : Number(str);
    if (!finite(val)) errors[key] = "Enter a finite numeric value.";
    else values[key] = val;
  }
  if (Object.keys(errors).length) return { values, errors };
  const ranged = (key, min, max, inclusiveMin = true) => {
    const value = values[key];
    if ((inclusiveMin ? value < min : value <= min) || value > max) {
      errors[key] = "Enter a value " + (inclusiveMin ? "from " + min : "greater than " + min) + " to " + max + ".";
    }
  };
  ranged("temperature_yellow_c", 0, 50); ranged("temperature_red_c", 0, 50);
  ranged("humidity_yellow_pct", 0, 100); ranged("humidity_red_pct", 0, 100);
  ranged("temperature_hysteresis_c", 0, 5); ranged("humidity_hysteresis_pct", 0, 20);
  ranged("temperature_disagreement_c", 0, 20, false); ranged("humidity_disagreement_pct", 0, 100, false);
  if (!(values.temperature_yellow_c < values.temperature_red_c)) errors.temperature_red_c = "Red must be higher than yellow.";
  if (!(values.humidity_yellow_pct < values.humidity_red_pct)) errors.humidity_red_pct = "Red must be higher than yellow.";
  if (values.temperature_hysteresis_c >= values.temperature_red_c - values.temperature_yellow_c ||
      values.temperature_hysteresis_c > values.temperature_yellow_c) errors.temperature_hysteresis_c = "Hysteresis must be below the red–yellow gap and no greater than yellow.";
  if (values.humidity_hysteresis_pct >= values.humidity_red_pct - values.humidity_yellow_pct ||
      values.humidity_hysteresis_pct > values.humidity_yellow_pct) errors.humidity_hysteresis_pct = "Hysteresis must be below the red–yellow gap and no greater than yellow.";
  return { values, errors };
}
async function saveSettings(event) {
  event.preventDefault();
  if (!state.editing || !settingsCanEdit() || state.saving || state.conflict) return;
  const { values, errors } = collectDraft();
  if (Object.keys(errors).length) {
    fieldErrors(errors);
    setSettingsFeedback("Please correct the marked fields. Your changes have not been saved.", "error");
    return;
  }
  clearFieldErrors();
  const patch = {};
  for (const key of SETTING_KEYS) if (values[key] !== state.settings.ventilation[key]) patch[key] = values[key];
  if (!Object.keys(patch).length) {
    setSettingsFeedback("No changed values to save.");
    return;
  }
  // This token exists only for this request, not in application state or persistent browser storage.
  let token = $("admin-token").value;
  if (!token.trim()) {
    setSettingsFeedback("An approved admin credential is required to save.", "error");
    $("admin-token").focus();
    return;
  }
  const revision = state.settings.revision;
  $("admin-token").value = "";
  state.saving = true;
  setSettingsFeedback("Saving changes to the local service…");
  renderSettingsAccess();
  try {
    const promise = request("/api/v1/settings", {
      method: "PATCH", headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
      body: JSON.stringify({ revision, ventilation: patch }),
    });
    token = "";
    const reply = await promise;
    if (!validateSettings(reply) || reply.revision <= revision) throw new Error("Settings reply was not confirmed.");
    state.settings = reply;
    state.editing = false; state.conflict = false;
    populateSettings();
    setSettingsFeedback("Saved revision " + reply.revision + ". Waiting for the newly reported ventilation decision and LED command.", "success");
    refreshStatus();
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      state.conflict = true;
      const current = error.detail?.current_revision;
      setSettingsFeedback("Saved settings have changed" +
        (Number.isSafeInteger(current) ? " (server revision " + current + ")" : "") +
        ". Your draft is retained. Discard and reload current settings before applying a new change.", "error");
    } else if (error instanceof ApiError && error.status === 401) {
      setSettingsFeedback("Admin credential not accepted. Your draft is retained; enter the correct credential to retry.", "error");
    } else if (error instanceof ApiError && error.status === 403) {
      state.settings = { ...state.settings, writes_enabled: false };
      setSettingsFeedback("Writes are disabled for this connection. The draft has not been saved.", "error");
    } else if (error instanceof ApiError && error.status === 422) {
      const fieldMap = {};
      if (Array.isArray(error.detail?.fields)) {
        for (const entry of error.detail.fields) {
          const key = typeof entry?.path === "string" ? entry.path.replace(/^ventilation\./, "") : "";
          if (SETTING_KEYS.includes(key) && typeof entry.message === "string") fieldMap[key] = entry.message;
        }
      }
      // Re-enable controls before moving focus to any rejected field.
      state.saving = false;
      renderSettingsAccess();
      fieldErrors(fieldMap);
      setSettingsFeedback("The server rejected these settings. Your draft is retained.", "error");
    } else {
      setSettingsFeedback("Could not confirm the save. Your draft is retained. Reload saved settings if the request may have reached the server.", "error");
    }
  } finally {
    token = "";
    $("admin-token").value = "";
    state.saving = false;
    renderSettingsAccess();
  }
}

/* Navigation, isolated polling and lifecycle. */
function validateStatus(body) {
  // Report unknown mode safely instead of labeling data LIVE; unknown additive fields are ignored.
  return Array.isArray(body.sensors) && object(body.ventilation) && object(body.led) && object(body.weather) &&
    object(body.health) && timestamp(body.server_time_ms);
}
function scheduleStatus() {
  clearTimeout(state.statusTimer);
  if (document.visibilityState === "visible") state.statusTimer = setTimeout(() => refreshStatus(), STATUS_POLL_MS);
}
async function refreshStatus() {
  clearTimeout(state.statusTimer);
  if (state.statusPending) { state.statusQueued = true; return; }
  state.statusPending = true;
  $("retry-status").disabled = true;
  let modeChanged = false, first = false, clockChanged=false;
  try {
    const reply = await request("/api/v1/status");
    if (!validateStatus(reply)) throw new Error("Unrecognized status response.");
    const oldMode = knownMode();
    first = state.status === null;
    modeChanged = !first && oldMode !== modeOf(reply.mode);
    clockChanged=!first&&sensorClockUncertain(state.status)!==sensorClockUncertain(reply);
    state.status = reply; state.statusError = null; state.lastStatusAt = Date.now();
    if (modeChanged||clockChanged) {
      state.history = null; state.historyKey = null; state.historyLastAt = null;
      state.historyController?.abort(); ++state.historyGeneration;
      state.historyPending = false;
      if (modeChanged&&state.editing) {
        state.conflict = true;
        setSettingsFeedback("Service mode changed. Your draft is retained. Review saved settings before another change.", "error");
      }
    }
    // A settings update from another client is never silently folded into a draft.
    if (state.editing && state.settings && Number.isSafeInteger(reply.settings_revision) &&
        reply.settings_revision !== state.settings.revision) {
      state.conflict = true;
      setSettingsFeedback("Server settings revision changed. Your draft is retained; reload current settings before saving.", "error");
    } else if (!state.editing && state.settings && Number.isSafeInteger(reply.settings_revision) &&
        reply.settings_revision !== state.settings.revision && !state.settingsLoading && !state.saving) {
      loadSettings();
    }
  } catch (error) {
    state.statusError = failureMessage(error);
  } finally {
    state.statusPending = false;
    renderHeader(); renderVentilation(); renderSensors(); renderWeather(); renderHealth(); renderSettingsAccess(); renderHistory(first || modeChanged || clockChanged);
    if ((first || modeChanged || clockChanged) && state.view !== "settings") refreshHistory();
    if (state.statusQueued && document.visibilityState === "visible") {
      state.statusQueued = false;
      refreshStatus();
    } else {
      state.statusQueued = false;
      scheduleStatus();
    }
  }
}

function chosenView() {
  const hash = location.hash.slice(1);
  return ["overview", "history", "settings"].includes(hash) ? hash : "overview";
}
function showView({ focus = false } = {}) {
  state.view = chosenView();
  for (const view of ["overview", "history", "settings"]) hidden("view-" + view, view !== state.view);
  for (const link of document.querySelectorAll(".tabs a")) {
    if (link.dataset.view === state.view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (focus) {
    const heading = $("" + state.view + "-title");
    heading.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "auto" });
  }
  if (state.view === "settings") {
    clearTimeout(state.historyTimer);
    loadSettings();
  } else if (!state.historyPending && !historyUsable()) refreshHistory();
  else scheduleHistory();
  renderHistory();
}
function applyLanguage(value) {
  if (!globalThis.ClassPiLocale) return;
  globalThis.ClassPiLocale.set(value);
  // Preserve all draft values, dirty flags, credential fields and navigation; just repaint labels.
  for (const [id, source] of localizedOutputs) $(id).textContent = tr(source);
  renderHeader(); renderVentilation(); renderSensors(); renderWeather(); renderHealth(); renderSettingsAccess();
  text("settings-revision", state.settings ? String(state.settings.revision) : "Not loaded");
  text("settings-interval", durationText(state.settings?.sampling?.interval_s));
  text("settings-stale", durationText(state.settings?.sampling?.stale_after_s));
  renderHistory();
}
function attachEvents() {
  $("language-select")?.addEventListener("change", (event) => applyLanguage(event.target.value));
  window.addEventListener("hashchange", () => {
    if (location.hash === "#main-content") {
      $("main-content").focus();
      return;
    }
    showView({ focus: true });
  });
  $("retry-status").addEventListener("click", () => { refreshStatus(); if (state.view !== "settings") refreshHistory(); });
  $("refresh-history").addEventListener("click", refreshHistory);
  $("history-controls").addEventListener("change", syncHistoryFilters);
  $("history-controls").addEventListener("submit", (event) => event.preventDefault());
  $("edit-settings").addEventListener("click", startEditing);
  $("reload-settings").addEventListener("click", () => loadSettings());
  $("discard-reload").addEventListener("click", () => loadSettings({ discardDraft: true }));
  $("cancel-settings").addEventListener("click", cancelEditing);
  $("settings-form").addEventListener("submit", saveSettings);
  for (const key of SETTING_KEYS) $(key).addEventListener("input", () => {
    $(key).removeAttribute("aria-invalid");
    text("error-" + key, "");
  });
  document.addEventListener("visibilitychange", () => {
    clearTimeout(state.statusTimer); clearTimeout(state.historyTimer);
    if (document.visibilityState === "visible") {
      if (state.status && !statusCurrent()) {
        state.statusError = "The previous status is old. Refreshing the local service.";
        renderHeader(); renderVentilation(); renderSensors(); renderWeather(); renderHealth(); renderSettingsAccess(); renderHistory(false);
      }
      refreshStatus();
      if (state.view !== "settings") refreshHistory();
      else if (!state.editing) loadSettings();
    }
  });
  // Browser online/offline events trigger a check, never prove the LAN service is reachable or not.
  window.addEventListener("online", refreshStatus);
  window.addEventListener("offline", refreshStatus);
  if ("ResizeObserver" in window) {
    const widths = new WeakMap();
    let frame;
    const observer = new ResizeObserver((entries) => {
      let changed = false;
      for (const entry of entries) {
        const width = Math.round(entry.contentRect.width);
        if (widths.get(entry.target) !== width) { widths.set(entry.target, width); changed = true; }
      }
      if (changed) {
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => {
          const data = historyUsable() ? state.history : null;
          drawChart($("preview-chart"), $("preview-selection"), data, "preview");
          drawChart($("history-chart"), $("history-selection"), data, "full");
        });
      }
    });
    observer.observe($("preview-chart")); observer.observe($("history-chart"));
  } else window.addEventListener("resize", renderHistory);
}
function boot() {
  globalThis.ClassPiLocale?.init();
  renderHeader(); renderVentilation(); renderSensors(); renderWeather(); renderHealth(); populateSettings(); renderSettingsAccess();
  attachEvents();
  // Initial status is the source of mode and server clock. History waits for a status attempt unless user navigates.
  state.view = chosenView();
  for (const view of ["overview", "history", "settings"]) hidden("view-" + view, view !== state.view);
  for (const link of document.querySelectorAll(".tabs a")) {
    if (link.dataset.view === state.view) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
  }
  loadSettings();
  refreshStatus().then(() => { if (!state.historyPending && !historyUsable() && state.view !== "settings") refreshHistory(); });
}
boot();
