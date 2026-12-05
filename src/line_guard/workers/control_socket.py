"""Local Unix socket control channel for account workers."""

import os
import signal
import socket
import threading
from pathlib import Path


class WorkerControlServer:
    """Permission-restricted local control channel."""

    def __init__(
        self,
        socket_path: str | Path,
        stop_event,
        terminate_process: bool = True,
    ) -> None:
        self.socket_path = str(socket_path)
        self.stop_event = stop_event
        self.terminate_process = terminate_process
        self._server = None
        self._thread = None
        self._ready = threading.Event()
        self._abstract = self.socket_path.startswith("\0")

    def start(self) -> None:
        if not self._abstract:
            path = Path(self.socket_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True)

        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(self.socket_path)

        if not self._abstract:
            os.chmod(self.socket_path, 0o600)

        server.listen(5)
        server.settimeout(0.5)

        self._server = server
        self._thread = threading.Thread(
            target=self._serve,
            name="worker-control",
            daemon=True,
        )
        self._thread.start()
        self._ready.wait(timeout=2)

        if not self._ready.is_set():
            self.close()
            raise RuntimeError("Worker control server failed to start.")

    def _serve(self) -> None:
        self._ready.set()

        while not self.stop_event.is_set():
            try:
                connection, _ = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            with connection:
                try:
                    connection.settimeout(2)
                    command = connection.recv(32).decode("utf-8").strip()

                    if command == "STOP":
                        connection.sendall(b"OK")
                        self.stop_event.set()

                        if self.terminate_process:
                            os.kill(os.getpid(), signal.SIGTERM)
                except (OSError, UnicodeDecodeError):
                    continue

    def close(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None

        if self._thread is not None:
            self._thread.join(timeout=1)
            self._thread = None

        if not self._abstract:
            Path(self.socket_path).unlink(missing_ok=True)


def request_worker_stop(
    socket_path: str | Path,
    timeout: float = 3.0,
) -> bool:
    """Request a worker to stop through its local control socket."""

    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client.settimeout(timeout)

    try:
        client.connect(str(socket_path))
        client.sendall(b"STOP")
        return client.recv(32) == b"OK"
    except OSError:
        return False
    finally:
        client.close()
