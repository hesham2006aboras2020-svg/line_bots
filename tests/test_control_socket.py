import multiprocessing
import threading
import time

from line_guard.workers.control_socket import (
    WorkerControlServer,
    request_worker_stop,
)


def test_control_socket_stops_worker(tmp_path):
    stop_event = threading.Event()
    socket_path = tmp_path / "worker.sock"
    server = WorkerControlServer(socket_path, stop_event, terminate_process=False)

    server.start()

    try:
        assert socket_path.exists()
        assert request_worker_stop(socket_path)
        assert stop_event.wait(timeout=1)
    finally:
        server.close()

    assert not socket_path.exists()


def test_control_socket_rejects_missing_server(tmp_path):
    socket_path = tmp_path / "missing.sock"

    assert not request_worker_stop(socket_path)
