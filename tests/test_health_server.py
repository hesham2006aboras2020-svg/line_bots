import json
import unittest
from urllib.request import urlopen
from http.server import ThreadingHTTPServer
from threading import Thread

from line_guard.health_server import HealthHandler


class HealthEndpointTests(unittest.TestCase):
    def test_health_endpoint_returns_process_status(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), HealthHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}/health") as response:
                payload = json.loads(response.read())
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(payload["mode"], "core-only")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
