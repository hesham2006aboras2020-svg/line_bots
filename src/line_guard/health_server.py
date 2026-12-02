"""Minimal process health endpoint for VPS/container supervision."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os

from .config import AppConfig
from .runtime import build_processor


class HealthHandler(BaseHTTPRequestHandler):
    processor = None

    def do_GET(self):
        if self.path != "/health":
            self.send_error(404)
            return
        payload = {"status": "ok", "service": "line-group-guard", "mode": "core-only"}
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def main() -> None:
    config = AppConfig.from_env()
    # Initialize durable storage before declaring the process healthy.
    HealthHandler.processor = build_processor(config)
    host = os.getenv("LINE_GUARD_HEALTH_HOST", "127.0.0.1")
    port = int(os.getenv("LINE_GUARD_HEALTH_PORT", "8080"))
    server = ThreadingHTTPServer((host, port), HealthHandler)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
