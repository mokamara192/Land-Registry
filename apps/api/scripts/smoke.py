"""Exercise the real ASGI server on loopback, then shut it down without touching data."""

import argparse
import json
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from app.core.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--field", action="store_true", help="Use the Phase 9 evidence environment")
    profile = "evidence" if parser.parse_args().field else "identity"
    settings = Settings(_env_file=ROOT / f"infrastructure/development/{profile}/.runtime/api.env")
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings),
            host="127.0.0.1",
            port=58005,
            access_log=False,
            proxy_headers=False,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("Smoke server failed to start")
            time.sleep(0.1)
        if not server.started:
            raise RuntimeError("Smoke server startup timeout")
        with httpx.Client(base_url="http://127.0.0.1:58005", timeout=5, trust_env=False) as client:
            expected = {
                "/health/live": 200,
                "/health/ready": 200,
                "/api/v1/auth/me": 401,
                "/api/v1/admin/health": 401,
                "/api/v1/parcels": 401,
                "/api/v1/maps/parcels": 401,
                "/api/v1/applications": 401,
                "/api/v1/field/assignments": 401,
                "/openapi.json": 200,
            }
            for route, status in expected.items():
                response = client.get(route)
                if response.status_code != status:
                    raise RuntimeError(f"Unexpected smoke result: {route} {response.status_code}")
            print(json.dumps({"live_http_checks": expected, "database": "real runtime role"}))
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if thread.is_alive():
            raise RuntimeError("Smoke server did not stop cleanly")


if __name__ == "__main__":
    main()
