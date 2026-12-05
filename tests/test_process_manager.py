import time

import pytest

from line_guard.workers.process_manager import AccountProcessManager


def wait_worker(account_id, session_path, stop_event):
    stop_event.wait(30)


def test_two_accounts_run_independently():
    manager = AccountProcessManager(wait_worker)

    try:
        manager.start("account_a", "session_a.json")
        manager.start("account_b", "session_b.json")

        assert manager.is_running("account_a")
        assert manager.is_running("account_b")

        manager.stop("account_a")

        assert manager.status("account_a") == "not_started"
        assert manager.is_running("account_b")
    finally:
        manager.stop_all()


def test_duplicate_running_account_is_rejected():
    manager = AccountProcessManager(wait_worker)

    try:
        manager.start("account_a", "session_a.json")

        with pytest.raises(RuntimeError):
            manager.start("account_a", "session_a.json")
    finally:
        manager.stop_all()


def test_stop_all_stops_every_worker():
    manager = AccountProcessManager(wait_worker)

    manager.start("account_a", "session_a.json")
    manager.start("account_b", "session_b.json")

    manager.stop_all()

    assert manager.status("account_a") == "not_started"
    assert manager.status("account_b") == "not_started"


def test_separate_managers_cannot_start_same_account(tmp_path):
    manager_a = AccountProcessManager(
        wait_worker,
        shutdown_timeout=2,
        lock_directory=tmp_path / "locks",
    )
    manager_b = AccountProcessManager(
        wait_worker,
        shutdown_timeout=2,
        lock_directory=tmp_path / "locks",
    )

    try:
        manager_a.start("account_a", "session_a.json")

        with pytest.raises(RuntimeError, match="lock"):
            manager_b.start("account_a", "session_a.json")

        assert manager_a.is_running("account_a")
        assert manager_b.status("account_a") == "running"
    finally:
        manager_a.stop_all()
        manager_b.stop_all()


def test_new_manager_detects_worker_started_by_another_manager(tmp_path):
    lock_directory = tmp_path / "locks"

    manager_a = AccountProcessManager(
        wait_worker,
        shutdown_timeout=2,
        lock_directory=lock_directory,
    )
    manager_b = AccountProcessManager(
        wait_worker,
        shutdown_timeout=2,
        lock_directory=lock_directory,
    )

    try:
        manager_a.start("account_a", "session_a.json")

        assert manager_a.status("account_a") == "running"
        assert manager_b.status("account_a") == "running"
    finally:
        manager_a.stop_all()
        manager_b.stop_all()


def test_second_manager_stops_external_worker(tmp_path):
    lock_directory = tmp_path / "locks"

    manager_a = AccountProcessManager(
        wait_worker,
        shutdown_timeout=3,
        lock_directory=lock_directory,
    )
    manager_b = AccountProcessManager(
        wait_worker,
        shutdown_timeout=3,
        lock_directory=lock_directory,
    )

    try:
        manager_a.start("external_stop_test", "session.json")

        assert manager_b.status("external_stop_test") == "running"

        manager_b.stop_external("external_stop_test")

        assert manager_b.status("external_stop_test") == "not_started"
    finally:
        manager_a.stop("external_stop_test")
