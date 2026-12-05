import os

from line_guard.workers.process_manager import read_process_identity


def test_current_process_identity_is_readable():
    identity = read_process_identity(os.getpid())

    assert identity is not None
    assert identity["pid"] == os.getpid()
    assert identity["state"] in {"R", "S", "D"}
    assert identity["start_time"]
    assert identity["boot_id"]


def test_missing_process_identity_returns_none():
    assert read_process_identity(999999999) is None
