from line_guard.workers.process_manager import AccountProcessManager


def wait_worker(account_id, session_path, stop_event):
    stop_event.wait(30)


def test_external_worker_identity_is_verified(tmp_path):
    manager = AccountProcessManager(
        wait_worker,
        lock_directory=tmp_path / "locks",
    )

    try:
        manager.start("identity_test", "session_test.json")

        identity = manager._read_external_worker_identity("identity_test")

        assert identity is not None
        assert identity["account_id"] == "identity_test"
        assert identity["pid"] > 0

    finally:
        manager.stop_all()


def test_external_worker_identity_rejects_mismatched_start_time(tmp_path):
    import json

    manager = AccountProcessManager(
        wait_worker,
        lock_directory=tmp_path / "locks",
    )

    try:
        manager.start("identity_test", "session_test.json")
        lock_path = manager._lock_path("identity_test")
        metadata = json.loads(lock_path.read_text())

        metadata["start_time"] = "invalid-start-time"
        lock_path.write_text(json.dumps(metadata))

        assert manager._read_external_worker_identity("identity_test") is None

    finally:
        manager.stop_all()


def test_worker_stops_after_sigterm(tmp_path):
    import os
    import signal
    import time

    manager = AccountProcessManager(
        wait_worker,
        lock_directory=tmp_path / "locks",
    )

    try:
        manager.start("signal_test", "session_test.json")
        identity = manager._read_external_worker_identity("signal_test")

        assert identity is not None

        os.kill(identity["pid"], signal.SIGTERM)

        deadline = time.monotonic() + 3
        while manager.status("signal_test") == "running":
            if time.monotonic() >= deadline:
                raise AssertionError("Worker did not stop after SIGTERM.")
            time.sleep(0.05)

        assert manager.status("signal_test") == "stopped"

    finally:
        manager.stop_all()
