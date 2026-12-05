import json

from line_guard.workers.process_manager import AccountProcessManager


def wait_worker(account_id, session_path, stop_event):
    stop_event.wait(30)


def test_lock_file_contains_process_identity(tmp_path):
    manager = AccountProcessManager(
        wait_worker,
        lock_directory=tmp_path / "locks",
    )

    try:
        manager.start("account_test", "session_test.json")

        metadata = json.loads(
            manager._lock_path("account_test").read_text()
        )

        assert metadata["account_id"] == "account_test"
        assert metadata["pid"] > 0
        assert metadata["start_time"]
        assert metadata["boot_id"]

    finally:
        manager.stop_all()
