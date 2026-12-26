/* Node-only contract/DOM-logic checks, not a real browser, network, or physical test. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const root = path.resolve(__dirname, "../..");
const localeSource = fs.readFileSync(path.join(root, "web/assets/locale.js"), "utf8");
const original = fs.readFileSync(path.join(root, "web/assets/dashboard.js"), "utf8");
assert.match(original, /\nboot\(\);\s*$/);
const source = original.replace(/\nboot\(\);\s*$/, "\n");
const contract = fs.readFileSync(path.join(root, "docs/api-contract.md"), "utf8");
const examples = Array.from(contract.matchAll(/^\s*```json[ \t]*\n([\s\S]*?)^\s*```[ \t]*$/gm), (match) => JSON.parse(match[1].trim()));
const baseStatus = examples.find((example) => example.health && example.sensors);
const baseHistory = examples.find((example) => example.series);
const baseSettings = examples.find((example) => example.sampling && example.writes_enabled);
assert(baseStatus && baseHistory && baseSettings);

class StubElement {
  constructor(tag = "div") {
    this.tag = tag; this.children = []; this.attributes = {}; this.dataset = {}; this.value = "";
    this.hidden = false; this.disabled = false; this.className = ""; this.textContent = "";
    this.clientWidth = 720; this.handlers = {};
  }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  removeAttribute(key) { delete this.attributes[key]; if (key === "data-desired") delete this.dataset.desired; }
  querySelector() { return this.traffic || (this.traffic = new StubElement("traffic")); }
  closest() { return new StubElement(); }
  contains() { return false; }
  addEventListener(key, handler) { this.handlers[key] = handler; }
  focus() {}
}
function allText(node) {
  if (typeof node === "string") return node;
  return String(node.textContent || "") + " " + node.children.map(allText).join(" ");
}
function findTags(node, tag) {
  if (!node || typeof node === "string") return [];
  return [...(node.tag === tag ? [node] : []), ...node.children.flatMap((child) => findTags(child, tag))];
}
function environment() {
  const elements = new Map();
  const element = (id) => {
    if (!elements.has(id)) elements.set(id, new StubElement());
    return elements.get(id);
  };
  const ctx = vm.createContext({
    document: {
      getElementById: element, createElement: (tag) => new StubElement(tag),
      createElementNS: (_, tag) => new StubElement(tag), createTextNode: (content) => String(content),
      activeElement: null, documentElement: {lang: "en"},
    },
    location: { hostname: "localhost" }, Date, Intl, URLSearchParams, AbortController, setTimeout, clearTimeout, requestAnimationFrame: (fn) => { fn(); },
    inputStatus: structuredClone(baseStatus), inputHistory: structuredClone(baseHistory),
    inputSettings: structuredClone(baseSettings),
  });
  vm.runInContext(localeSource, ctx);
  vm.runInContext(source, ctx);
  vm.runInContext("state.status = inputStatus; state.settings = inputSettings; state.lastStatusAt = Date.now();", ctx);
  return { ctx, element, run: (code) => vm.runInContext(code, ctx) };
}

test("accepted REST history fixture: independent series, null gaps, authoritative summary", () => {
  const { run } = environment();
  assert.equal(run("validateHistory(inputHistory, {metric:'temperature_c', sensorIds:['dht22','bme280']}, inputHistory.from_ms,inputHistory.to_ms)"), true);
  assert.equal(run("inputHistory.series[1].points[1].mean = 0; validateHistory(inputHistory, {metric:'temperature_c', sensorIds:['dht22','bme280']}, inputHistory.from_ms,inputHistory.to_ms)"), false);
  assert.equal(run("inputHistory.series[1].points[1].mean = null; inputHistory.series[0].summary.count=4; validateHistory(inputHistory, {metric:'temperature_c', sensorIds:['dht22','bme280']}, inputHistory.from_ms,inputHistory.to_ms)"), false);
});
test("measurement quality: failure overrides historically fresh health; browser stale and future clock not current", () => {
  const { run } = environment();
  const evaluate = "measurementState(state.status.sensors[0],state.status.sensors[0].measurements[0],state.status.health.sensors[0]).state";
  assert.equal(run(evaluate), "good");
  assert.equal(run("state.status.sensors[0].measurements[0].quality='unavailable'; state.status.sensors[0].measurements[0].value=null; " + evaluate), "bad");
  assert.equal(run("state.status.sensors[0].measurements[0].quality='valid'; state.status.sensors[0].measurements[0].value=21.5; state.statusError='offline'; " + evaluate), "stale");
  assert.equal(run("state.statusError=null; state.status.sensors[0].captured_at_ms=state.status.server_time_ms+1; " + evaluate), "stale");
});
test("UI recommendation state: yellow fail-safe, mock LED, decision mismatch and offline current-state removal", () => {
  const { run, element } = environment();
  run("renderVentilation()");
  assert.match(element("recommendation-title").textContent, /Within configured thresholds/);
  assert.equal(element("ventilation-card").dataset.level, "green");
  assert.equal(element("led-tag").textContent, "Simulated");
  assert.match(element("led-detail").textContent, /Physical illumination not independently verified/);
  run("state.status.ventilation.desired_level='yellow'; state.status.ventilation.quality='unavailable'; state.status.ventilation.decision_id='new-id'; renderVentilation()");
  assert.equal(element("ventilation-card").dataset.level, "yellow");
  assert.equal(element("decision-quality").textContent, "Inputs unavailable");
  assert.equal(element("led-tag").textContent, "Pending / older");
  run("state.statusError='network loss'; renderVentilation()");
  assert.equal(element("ventilation-card").dataset.level, "unknown");
  assert.match(element("recommendation-title").textContent, /Last recommendation/);
  run("state.statusError=null; state.status.ventilation.desired_level='green'; renderVentilation()");
  assert.equal(element("ventilation-card").dataset.level, "unknown");
  assert.equal(element("recommendation-title").textContent, "Recommendation unavailable");
});
test("source provenance and integration states remain independent; missing weather values not zero", () => {
  const { run, element } = environment();
  run("renderHeader(); renderHealth()");
  assert.match(element("mode-badge").textContent, /MOCK/);
  assert.match(allText(element("health-content")), /School MQTT/);
  assert.match(allText(element("health-content")), /Disabled/);
  run(`state.status.weather={status:'stale',source:'Open-Meteo',location:{latitude:0,longitude:0},
     observed_at_ms:1798210000000,fetched_at_ms:1798211000000,values:{temperature_c:null,humidity_pct:82,
     apparent_temperature_c:null,weather_code:3,precipitation_mm:0,wind_speed_kmh:null},error_code:'partial_response'};
     state.status.health.mqtt={status:'connected',last_attempt_at_ms:null,last_ack_at_ms:null,last_error_code:'ack_timeout',skipped_count:2};
     renderWeather(); renderHealth();`);
  assert.equal(element("weather-badge").textContent, "Stale weather");
  assert.match(allText(element("weather-content")), /Unavailable/);
  assert.match(allText(element("weather-content")), /Model valid time/);
  assert.match(allText(element("health-content")), /Connected/);
  assert.match(allText(element("health-content")), /Last broker ACK: Not recorded/);
});
test("settings require current loopback origin and server enable; validate fields without user credential", () => {
  const { run, element } = environment();
  assert.equal(run("validateSettings(inputSettings)"), true);
  assert.equal(run("settingsCanEdit()"), true);
  assert.equal(run("location.hostname='192.168.1.10'; settingsCanEdit()"), false);
  assert.equal(run("location.hostname='localhost'; state.settings.writes_enabled=false; settingsCanEdit()"), false);
  run("state.settings.writes_enabled=true; populateSettings()");
  assert.equal(run("Object.keys(collectDraft().errors).length"), 0);
  element("temperature_red_c").value = "10";
  assert.match(run("collectDraft().errors.temperature_red_c"), /higher than yellow/);
  element("temperature_red_c").value = "";
  assert.match(run("collectDraft().errors.temperature_red_c"), /finite/);
  run("state.statusError='offline'; renderSettingsAccess()");
  assert.equal(element("edit-settings").disabled, true);
});
test("actual chart drawing logic makes a separate SVG path segment after a missing bucket", () => {
  const { ctx, run } = environment();
  ctx.chart = new StubElement(); ctx.tooltip = new StubElement();
  run(`const specimen={mode:'mock',metric:'temperature_c',unit:'°C',from_ms:0,to_ms:3000,bucket_ms:1000,series:[
    {sensor_id:'dht22',summary:{count:2,min:1,max:3,mean:2},points:[
      {start_ms:0,end_ms:1000,count:1,min:1,max:1,mean:1},
      {start_ms:1000,end_ms:2000,count:0,min:null,max:null,mean:null},
      {start_ms:2000,end_ms:3000,count:1,min:3,max:3,mean:3}
    ]}
  ]}; drawChart(chart,tooltip,specimen,'full');`);
  const paths = findTags(ctx.chart, "path");
  assert.equal(paths.length, 1);
  assert.equal((paths[0].attributes.d.match(/M /g) || []).length, 2);
  assert.equal((paths[0].attributes.d.match(/L /g) || []).length, 0);
  assert.match(allText(ctx.tooltip), /DHT22/);
  const yLabels = findTags(ctx.chart, "text").filter((label) => label.attributes["dominant-baseline"] === "middle").map((label) => label.textContent);
  assert.equal(yLabels.length, 5);
  assert.equal(new Set(yLabels).size, 5, "narrow data ranges still need distinct y-axis labels");
});


test("German interface preserves mock/live provenance, raw data, source quality and draft settings; switch restores English", () => {
  const { run, element } = environment();
  const before = run("JSON.stringify(state.status)");
  run("ClassPiLocale.set('de'); renderHeader(); renderVentilation(); renderSensors(); renderWeather(); renderHealth();");
  assert.match(element("mode-badge").textContent, /MOCK · SIMULIERT/);
  assert.match(element("provenance-title").textContent, /keine realen Raumklimamessungen/);
  assert.match(element("recommendation-title").textContent, /Innerhalb eingestellter Grenzwerte/);
  assert.equal(element("decision-quality").textContent, "Aktuelle Eingangswerte");
  assert.equal(element("led-tag").textContent, "Simuliert");
  assert.match(element("led-detail").textContent, /nicht unabhängig überprüft/);
  assert.match(allText(element("sensor-grid")), /DHT22/);
  assert.match(allText(element("sensor-grid")), /BME280/);
  assert.match(allText(element("sensor-grid")), /21,5/);
  assert.equal(run("JSON.stringify(state.status)"), before, "locale must not mutate telemetry");
  run("state.status.ventilation.desired_level='yellow'; state.status.ventilation.quality='unavailable'; renderVentilation();");
  assert.equal(element("ventilation-card").dataset.level, "yellow");
  assert.match(element("recommendation-description").textContent, /Keine aktuellen, nutzbaren Messwerte/);
  run("state.editing=true; $('temperature_red_c').value='29'; setSettingsFeedback('Draft discarded. No settings request was made.'); applyLanguage('en');");
  assert.equal(element("temperature_red_c").value, "29");
  assert.equal(element("recommendation-title").textContent, "Ventilation caution");
  assert.equal(element("settings-feedback").textContent, "Draft discarded. No settings request was made.");
  assert.equal(run("ClassPiLocale.language()"), "en");
});
test("local dictionary covers safety labels, dynamic messages and unknown original detail", () => {
  const { run } = environment();
  run("ClassPiLocale.set('de')");
  assert.equal(run("tr('No result for the latest decision; prior command not shown as applied.')"), "Kein Ergebnis für die letzte Entscheidung; der vorherige Befehl wird nicht als angewendet angezeigt.");
  assert.match(run("tr('Last recommendation: Ventilate now')"), /Letzte Empfehlung: Jetzt lüften/);
  assert.match(run("tr('Saved revision 12. Waiting for the newly reported ventilation decision and LED command.')"), /Revision 12 gespeichert/);
  assert.equal(run("tr('Unreviewed sensor detail XYZ')"), "Unreviewed sensor detail XYZ");
  assert.equal(run("tr('DHT22')"), "DHT22");
});
