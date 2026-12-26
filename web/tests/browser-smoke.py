"""Optional actual-browser fixture smoke test; all API data are synthetic, no external requests."""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
CONTRACT = (ROOT / "docs" / "api-contract.md").read_text()
EXAMPLES = [
    json.loads(match.strip())
    for match in re.findall(r"^\s*```json[ \t]*\n(.*?)^\s*```[ \t]*(?:\n|$)", CONTRACT, re.M | re.S)
]
STATUS_EXAMPLE = next(v for v in EXAMPLES if "sensors" in v and "health" in v)
SETTINGS_EXAMPLE = next(v for v in EXAMPLES if "writes_enabled" in v)
ORIGIN = "http://localhost:8765"
LAN_ORIGIN = "http://smartclassroom.test"


class Fixture:
    """Serve the actual HTML/assets and bounded mock contract responses in Playwright routes."""

    def __init__(self) -> None:
        self.status = copy.deepcopy(STATUS_EXAMPLE)
        self.settings = copy.deepcopy(SETTINGS_EXAMPLE)
        self.token = secrets.token_urlsafe(18)  # Test-only credential, never output or retained.
        self.fail_status = False
        self.conflict_once = False
        self.patches = 0
        self.history_queries: list[dict] = []
        self.unexpected: list[str] = []

    @staticmethod
    def error(route, status: int, code: str, current_revision: int | None = None) -> None:
        route.fulfill(
            status=status,
            json={
                "error": {
                    "code": code,
                    "message": "Synthetic fixture rejected request.",
                    "fields": [],
                    "current_revision": current_revision,
                }
            },
        )

    def history(self, query: dict) -> dict:
        metric = query["metric"][0]
        from_ms, to_ms = int(query["from_ms"][0]), int(query["to_ms"][0])
        sensor_ids = query["sensor_ids"][0].split(",")
        interval = to_ms - from_ms
        width = max(60_000, math.ceil(interval / 500 / 1000) * 1000)
        count = math.ceil(interval / width)
        unit = {"temperature_c": "°C", "humidity_pct": "%", "pressure_hpa": "hPa"}[metric]
        initial = {"temperature_c": 21.5, "humidity_pct": 48.5, "pressure_hpa": 1013.2}[metric]
        series = []
        for sensor in sensor_ids:
            values = initial + (0.2 if sensor == "bme280" else 0)
            raw = {0: [values, values + 1], 2: [values + 2], 3: [values + 3]}
            if sensor == "bme280":
                raw[3] = []
            all_values = []
            points = []
            for index in range(count):
                nums = raw.get(index, [])
                all_values.extend(nums)
                start = from_ms + index * width
                points.append(
                    {
                        "start_ms": start,
                        "end_ms": min(start + width, to_ms),
                        "count": len(nums),
                        "min": min(nums) if nums else None,
                        "max": max(nums) if nums else None,
                        "mean": sum(nums) / len(nums) if nums else None,
                    }
                )
            series.append(
                {
                    "sensor_id": sensor,
                    "points": points,
                    "summary": {
                        "count": len(all_values),
                        "min": min(all_values),
                        "max": max(all_values),
                        "mean": sum(all_values) / len(all_values),
                    },
                }
            )
        return {
            "mode": "mock",
            "metric": metric,
            "unit": unit,
            "from_ms": from_ms,
            "to_ms": to_ms,
            "bucket_ms": width,
            "series": series,
        }

    def handle(self, route) -> None:
        request = route.request
        url = urlsplit(request.url)
        if url.netloc not in ("localhost:8765", "smartclassroom.test"):
            self.unexpected.append(url.hostname or "unknown external host")
            route.abort()
            return
        static = {
            "/": ("index.html", "text/html"),
            "/assets/dashboard.css": ("assets/dashboard.css", "text/css"),
            "/assets/dashboard.js": ("assets/dashboard.js", "application/javascript"),
            "/assets/locale.js": ("assets/locale.js", "application/javascript"),
            **{
                "/assets/fonts/" + name: ("assets/fonts/" + name, "font/ttf")
                for name in (
                    "IBMPlexSans_400Regular.ttf",
                    "IBMPlexSans_700Bold.ttf",
                    "SpaceGrotesk_400Regular.ttf",
                    "SpaceGrotesk_700Bold.ttf",
                )
            },
            "/assets/favicon.svg": ("assets/favicon.svg", "image/svg+xml"),
        }
        if url.path in static:
            name, content_type = static[url.path]
            route.fulfill(path=WEB / name, content_type=content_type)
        elif url.path == "/api/v1/status":
            if self.fail_status:
                route.abort()
            else:
                self.status["settings_revision"] = self.settings["revision"]
                route.fulfill(json=self.status)
        elif url.path == "/api/v1/history":
            query = parse_qs(url.query)
            self.history_queries.append(query)
            route.fulfill(json=self.history(query))
        elif url.path == "/api/v1/settings" and request.method == "GET":
            route.fulfill(json=self.settings)
        elif url.path == "/api/v1/settings" and request.method == "PATCH":
            self.patches += 1
            if not self.settings["writes_enabled"]:
                self.error(route, 403, "settings_write_disabled")
            elif request.headers.get("authorization") != "Bearer " + self.token:
                self.error(route, 401, "unauthorized")
            elif self.conflict_once:
                self.conflict_once = False
                self.settings["revision"] += 1
                self.error(route, 409, "revision_conflict", self.settings["revision"])
            else:
                body = request.post_data_json
                if body["revision"] != self.settings["revision"]:
                    self.error(route, 409, "revision_conflict", self.settings["revision"])
                    return
                self.settings["ventilation"].update(body["ventilation"])
                self.settings["revision"] += 1
                route.fulfill(json=self.settings)
        else:
            self.unexpected.append(url.path)
            self.error(route, 404, "not_found")


def check_width(page) -> None:
    assert page.evaluate(
        "document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"
    ), "Horizontal page overflow"


def run(browser, screenshots: Path | None) -> None:
    fixture = Fixture()
    context = browser.new_context(viewport={"width": 1280, "height": 720}, reduced_motion="reduce")
    context.route("**/*", fixture.handle)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ORIGIN)
    expect(page.locator("#mode-badge")).to_contain_text("MOCK")
    expect(page.locator("#connection-label")).to_have_text("Local service online")
    expect(page.locator("#recommendation-title")).to_contain_text("Within configured thresholds")
    expect(page.locator("#led-tag")).to_have_text("Simulated")
    expect(
        page.locator(
            ".sensor-panel[data-sensor-id='dht22'] [data-metric='temperature_c'] .metric-value"
        )
    ).to_have_text(re.compile(r"21[.,]5"))
    expect(
        page.locator(
            ".sensor-panel[data-sensor-id='bme280'] [data-metric='pressure_hpa'] .metric-unit"
        )
    ).to_have_text("hPa")
    expect(page.locator("#weather-badge")).to_have_text("Not configured")
    expect(page.locator("#preview-chart svg")).to_be_visible(timeout=7000)
    check_width(page)
    if screenshots:
        page.screenshot(path=screenshots / "mock-overview-desktop.png", full_page=True)

    page.get_by_role("link", name="History", exact=True).click()
    expect(page.locator("#history-chart svg")).to_be_visible()
    expect(page.locator("#history-provenance")).to_contain_text("SIMULATED HISTORY")
    expect(
        page.locator(".stats-panel[data-sensor-id='dht22'] [data-summary='count'] dd")
    ).to_have_text("4")
    path_data = page.locator("#history-chart path[data-sensor='dht22']").get_attribute("d")
    assert path_data.count("M ") >= 2, "Chart connected a missing bucket"
    page.locator("#history-chart svg").focus()
    page.keyboard.press("Home")
    expect(page.locator("#history-selection")).to_contain_text("2 valid")
    check_width(page)
    if screenshots:
        page.screenshot(path=screenshots / "mock-history-desktop.png", full_page=True)
    page.locator("#metric-select").select_option("pressure_hpa")
    expect(page.locator("#history-period")).to_contain_text("Pressure")
    expect(page.locator("input[name=sensor][value=dht22]")).not_to_be_visible()
    expect(page.locator(".stats-panel[data-sensor-id=bme280]")).to_be_visible()
    expect(page.locator(".stats-panel[data-sensor-id=dht22]")).not_to_be_visible()

    page.get_by_role("link", name="Overview", exact=True).click()
    fixture.fail_status = True
    page.evaluate("window.dispatchEvent(new Event('offline'))")
    expect(page.locator("#network-banner")).to_be_visible()
    expect(page.locator("#recommendation-title")).to_contain_text("Last recommendation")
    expect(page.locator("#ventilation-card")).to_have_attribute("data-level", "unknown")
    fixture.fail_status = False
    page.locator("#retry-status").click()
    expect(page.locator("#network-banner")).not_to_be_visible()

    # A missing latest reading must not be shown as valid because prior health is recent.
    old = copy.deepcopy(fixture.status)
    fixture.status["sensors"][0]["status"] = "error"
    fixture.status["sensors"][0]["error_code"] = "read_error"
    for measurement in fixture.status["sensors"][0]["measurements"]:
        measurement["value"], measurement["quality"] = None, "unavailable"
    fixture.status["ventilation"]["desired_level"] = "yellow"
    fixture.status["ventilation"]["quality"] = "degraded"
    fixture.status["ventilation"]["decision_id"] = "fixture-new-decision"
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator("#decision-quality")).to_have_text("Degraded inputs")
    expect(page.locator("#ventilation-card")).to_have_attribute("data-level", "yellow")
    expect(page.locator("#led-tag")).to_have_text("Pending / older")
    expect(
        page.locator(
            ".sensor-panel[data-sensor-id='dht22'] [data-metric='temperature_c'] .metric-value"
        )
    ).to_have_text("—")
    fixture.status = old
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(page.locator("#decision-quality")).to_have_text("Fresh inputs")

    page.get_by_role("link", name="Settings", exact=True).click()
    expect(page.locator("#edit-settings")).to_be_enabled()
    page.locator("#edit-settings").click()
    page.locator("#temperature_red_c").fill("10")
    page.locator("#save-settings").click()
    expect(page.locator("#error-temperature_red_c")).to_contain_text("higher")
    assert fixture.patches == 0
    page.locator("#temperature_red_c").fill("29")
    page.locator("#admin-token").fill("synthetic-wrong-test-value")
    page.locator("#save-settings").click()
    expect(page.locator("#settings-feedback")).to_contain_text("not accepted")
    expect(page.locator("#temperature_red_c")).to_have_value("29")
    expect(page.locator("#admin-token")).to_have_value("")
    page.locator("#admin-token").fill(fixture.token)
    page.locator("#save-settings").click()
    expect(page.locator("#settings-feedback")).to_contain_text("Saved revision")
    expect(page.locator("#settings-revision")).to_have_text("1")
    assert fixture.settings["ventilation"]["temperature_red_c"] == 29
    page.locator("#edit-settings").click()
    page.locator("#temperature_red_c").fill("30")
    page.locator("#admin-token").fill(fixture.token)
    fixture.conflict_once = True
    page.locator("#save-settings").click()
    expect(page.locator("#settings-feedback")).to_contain_text("draft is retained")
    expect(page.locator("#temperature_red_c")).to_have_value("30")
    expect(page.locator("#discard-reload")).to_be_visible()
    page.locator("#discard-reload").click()
    expect(page.locator("#settings-revision")).to_have_text("2")
    expect(page.locator("#temperature_red_c")).to_have_value("29")
    assert page.evaluate(
        "localStorage.length === 0 && sessionStorage.length === 0"
    )  # no locale chosen yet

    # Locale selection is the only persisted preference and never affects API credentials.
    page.locator("#language-select").select_option("de")
    expect(page.locator("html")).to_have_attribute("lang", "de")
    expect(page.get_by_role("link", name="Übersicht", exact=True)).to_be_visible()
    expect(page.locator("#mode-badge")).to_contain_text("SIMULIERT")
    page.get_by_role("link", name="Übersicht", exact=True).click()
    expect(page.locator("#recommendation-title")).to_contain_text(
        "Innerhalb eingestellter Grenzwerte"
    )
    expect(page.locator("#led-tag")).to_have_text("Simuliert")
    check_width(page)
    if screenshots:
        page.screenshot(path=screenshots / "mock-overview-de-desktop.png", full_page=True)
    page.reload()
    expect(page.locator("#language-select")).to_have_value("de")
    page.locator("#language-select").select_option("en")
    expect(page.get_by_role("link", name="Overview", exact=True)).to_be_visible()
    assert page.evaluate(
        "localStorage.length === 1 && localStorage.getItem('classpi.ui-language') === 'en' && sessionStorage.length === 0"
    )

    page.set_viewport_size({"width": 360, "height": 800})
    for view in ("Overview", "History", "Settings"):
        page.get_by_role("link", name=view, exact=True).click()
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        check_width(page)
        if screenshots:
            page.screenshot(path=screenshots / f"mock-{view.lower()}-mobile.png", full_page=True)
    page.set_viewport_size({"width": 320, "height": 720})
    check_width(page)
    page.get_by_role("link", name="Overview", exact=True).click()
    check_width(page)
    page.locator("#language-select").select_option("de")
    expect(page.locator("#provenance-title")).to_contain_text("keine realen Raumklimamessungen")
    assert (
        page.locator("#ventilation-card").bounding_box()["y"]
        < page.locator(".refresh-meta").bounding_box()["y"]
    )
    check_width(page)
    page.locator("#language-select").select_option("en")

    # Even accidentally enabled fixture settings must not prompt for credentials on a LAN origin.
    visitor = context.new_page()
    visitor.goto(LAN_ORIGIN + "/#settings")
    expect(visitor.locator("#settings-revision")).to_have_text("2")
    expect(visitor.locator("#edit-settings")).to_be_disabled()
    expect(visitor.locator("#admin-token")).not_to_be_visible()
    expect(visitor.locator("#settings-state-title")).to_have_text("Read-only dashboard")
    assert not errors, "Browser JS errors: " + "; ".join(errors)
    assert not fixture.unexpected, "Unexpected requests: " + ", ".join(fixture.unexpected)
    context.close()
    print(
        "PASS: browser fixture UI, simulated provenance, independent sensors, chart gap/summary/keyboard/pressure filters, stale recovery, settings validation/auth/revision, 1280/360/320px widths, loopback-only edits and no unexpected network requests."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--browser-executable",
        type=str,
        help="Optional installed Chromium executable; default is Playwright-managed browser.",
    )
    parser.add_argument(
        "--screenshots",
        type=Path,
        help="Optional output folder for explicitly simulated screenshots; outside web/ recommended.",
    )
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        options = {"headless": True}
        if args.browser_executable:
            options["executable_path"] = args.browser_executable
        browser = playwright.chromium.launch(**options)
        try:
            run(browser, args.screenshots)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
