"""Run a single local Smart Classroom web/collector process."""

from __future__ import annotations

import sys

import uvicorn

from .app import create_app
from .settings import AppConfig


def main() -> int:
    try:
        config = AppConfig.from_env()
        app = create_app(config)
    except ValueError:
        print("Invalid Smart Classroom configuration or unsupported live mode.", file=sys.stderr)
        return 2
    uvicorn.run(
        app,
        host=config.host,
        port=config.port,
        workers=1,
        reload=False,
        proxy_headers=False,
        access_log=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
