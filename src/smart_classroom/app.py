"""Private LAN-facing read API, loopback-only administration, owned lifespan."""

from __future__ import annotations

import asyncio
import hmac
import ipaddress
import json
import logging
import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .collector import Backend, NullIntegrations, monotonic_ms, utc_ms
from .models import ApiError, parse_history_query, validation_error
from .settings import AppConfig, validate_settings_patch
from .storage import Storage, StorageError

logger = logging.getLogger(__name__)
MAX_SETTINGS_BODY = 16_384


class CollectorLease:
    """Prevent concurrent collector processes sharing one local state directory."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.handle: Any = None

    def __enter__(self) -> CollectorLease:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt

                self.handle.seek(0, os.SEEK_END)
                if self.handle.tell() == 0:
                    self.handle.write(b"\0")
                    self.handle.flush()
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.handle = None
            raise RuntimeError(
                "State directory already has an active collector or lock failed."
            ) from None
        return self

    def __exit__(self, *args: Any) -> None:
        if self.handle is not None:
            self.handle.close()  # OS releases the advisory lock even after process termination.
            self.handle = None


def _loopback_peer(request: Request) -> bool:
    # ASGI peer only, never X-Forwarded-For or arbitrary headers. A proxy/TLS
    # administrative route requires a separate reviewed implementation.
    if request.client is None:
        return False
    try:
        return ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        return False


def _writes_enabled(config: AppConfig, request: Request) -> bool:
    return config.writes_enabled and _loopback_peer(request)


def _authorize_settings(config: AppConfig, request: Request) -> None:
    if not _writes_enabled(config, request):
        raise ApiError(
            403,
            "settings_write_disabled",
            "Settings writes require configured loopback administration.",
        )
    authorization = request.headers.get("authorization", "")
    scheme, separator, supplied = authorization.partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not hmac.compare_digest(
            supplied.encode("utf-8"), (config.admin_token or "").encode("utf-8")
        )
    ):
        raise ApiError(401, "unauthorized", "Valid administrator credentials required.")


def _strict_object(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("Nonfinite JSON number")


async def _settings_body(request: Request) -> Any:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise ApiError(415, "unsupported_media_type", "Expected application/json.")
    payload = bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload) > MAX_SETTINGS_BODY:
            raise validation_error("body", "Settings request is too large.")
    try:
        return json.loads(
            bytes(payload).decode("utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=_reject_constant,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise ApiError(400, "malformed_json", "Request is not valid JSON.") from None


def _json(data: dict, status: int = 200, **extra: Any) -> JSONResponse:
    return JSONResponse(data, status_code=status, headers={"Cache-Control": "no-store", **extra})


def create_app(
    config: AppConfig | None = None,
    *,
    clock_ms: Callable[[], int] = utc_ms,
    monotonic_clock_ms: Callable[[], int] | None = None,
    sensors_factory: Callable[[], Any] | None = None,
    led_factory: Callable[[], Any] | None = None,
    integrations_factory: Callable[[], Any] | None = None,
) -> FastAPI:
    """Import-safe factory. Only approved mock adapters are enabled in MVP."""
    config = config or AppConfig.from_env()
    if config.mode != "mock":
        raise ValueError("Live mode is unavailable until real sensor adapters are approved.")

    api = FastAPI(
        title="Smart Classroom API v1",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        from .sensors import MockLed, make_mock_sensors

        with CollectorLease(config.state_dir / "collector.lock"):
            store = Storage(config.state_dir / "measurements.sqlite3")
            integration = None
            runtime = None
            task = None
            try:
                # The default integration factory receives no transport injection
                # or school credentials. Its default mode performs no network I/O.
                try:
                    if integrations_factory is None:
                        from .integrations import make_integrations

                        integration = make_integrations(
                            config.mode,
                            config.state_dir,
                            clock=clock_ms,
                            monotonic=monotonic_clock_ms or monotonic_ms,
                        )
                    else:
                        integration = integrations_factory()
                    await asyncio.to_thread(integration.start)
                except Exception:
                    logger.warning("Integration startup failed; local monitoring continues.")
                    if integration is not None:
                        try:
                            await asyncio.to_thread(integration.stop)
                        except Exception:
                            pass
                    integration = NullIntegrations(failure=True)
                sensors = (
                    sensors_factory()
                    if sensors_factory is not None
                    else make_mock_sensors(clock_ms=clock_ms)
                )
                led = led_factory() if led_factory is not None else MockLed(clock_ms=clock_ms)
                runtime = Backend(
                    config,
                    store,
                    sensors,
                    led,
                    integration,
                    clock_ms=clock_ms,
                    monotonic_clock_ms=monotonic_clock_ms,
                )
                app.state.runtime = runtime
                api.state.runtime = runtime
                # Start with a real simulated acquisition, not static API fixtures.
                await asyncio.to_thread(runtime.dispatch_pending_led)
                await runtime.collect_round()
                task = asyncio.create_task(runtime.run(), name="smart-classroom-collector")
                yield
            finally:
                drained = False
                try:
                    if runtime is not None:
                        runtime.stop_event.set()
                    if task is not None:
                        await task
                        drained = True
                finally:
                    try:
                        if runtime is not None:
                            await asyncio.to_thread(runtime.quiesce_publisher)
                        if integration is not None:
                            await asyncio.to_thread(integration.stop)
                    except Exception:
                        logger.warning("Integration shutdown failed.")
                    finally:
                        if drained and runtime is not None:
                            await asyncio.to_thread(runtime.finish_run)
                        store.close()
                        app.state.runtime = None
                        api.state.runtime = None

    app = FastAPI(
        title="Smart Classroom", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )

    def runtime() -> Backend:
        active = getattr(api.state, "runtime", None)
        if active is None:
            raise ApiError(503, "service_unavailable", "Monitoring service is not ready.")
        return active

    @api.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
        return _json(exc.body(), exc.status)

    @api.exception_handler(StorageError)
    async def storage_error_handler(request: Request, exc: StorageError) -> JSONResponse:
        error = ApiError(503, "storage_unavailable", "Local data storage is unavailable.")
        return _json(error.body(), error.status)

    @api.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code, message = {
            404: ("not_found", "API route not found."),
            405: ("method_not_allowed", "Request method is not supported."),
        }.get(exc.status_code, ("internal_error", "Request could not be completed."))
        return _json(
            ApiError(exc.status_code, code, message).body(), exc.status_code, **(exc.headers or {})
        )

    @api.exception_handler(Exception)
    async def internal_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unexpected backend request failure.")
        return _json(ApiError(500, "internal_error", "Unexpected service failure.").body(), 500)

    @api.get("/status")
    def status() -> JSONResponse:
        return _json(runtime().snapshot())

    @api.get("/history")
    def history(request: Request) -> JSONResponse:
        params: dict[str, str] = {}
        for key, value in request.query_params.multi_items():
            if key in params:
                raise validation_error("query", "Duplicate history query parameter.")
            params[key] = value
        query = parse_history_query(params, config.sample_interval_s)
        return _json(runtime().history(query))

    @api.get("/settings")
    def get_settings(request: Request) -> JSONResponse:
        result = runtime().get_settings()
        result["writes_enabled"] = _writes_enabled(config, request)
        return _json(result)

    @api.patch("/settings")
    async def patch_settings(request: Request) -> JSONResponse:
        _authorize_settings(config, request)
        body = await _settings_body(request)
        revision, changes = validate_settings_patch(body)
        result = await asyncio.to_thread(runtime().update_settings, revision, changes)
        result["writes_enabled"] = _writes_enabled(config, request)
        return _json(result)

    # Mount separately so static files cannot shadow API paths/methods.
    app.mount("/api/v1", api)

    @app.get("/")
    def index():
        index_path = config.web_dir / "index.html"
        if not index_path.is_file():
            return HTMLResponse(
                "<!doctype html><title>Smart Classroom</title>"
                "<h1>Smart Classroom</h1><p>Dashboard assets not installed.</p>",
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )
        return FileResponse(index_path, headers={"Cache-Control": "no-store"})

    assets_dir = config.web_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")
    return app
