
import pytest

from line_guard.platform_store import PlatformStore
from line_guard.workers.supervisor import AccountSupervisor


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class FakeProcessManager:
    def __init__(self):
        self.states = {}
        self.started = []

    def start(self, account_id, session_path):
        if self.states.get(account_id) == "running":
            raise RuntimeError("Already running.")
        self.states[account_id] = "running"
        self.started.append((account_id, session_path))

    def status(self, account_id):
        return self.states.get(account_id, "not_started")

    def stop(self, account_id):
        self.states[account_id] = "not_started"

    def crash(self, account_id):
        self.states[account_id] = "stopped"


def prepare_supervisor(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    store.bootstrap_owner("owner_1")
    store.register_account(
        "owner_1",
        "account_a",
        "tenant_a",
        "Account A",
        "/sessions/account_a.json",
    )

    manager = FakeProcessManager()
    clock = FakeClock()

    supervisor = AccountSupervisor(
        store=store,
        owner_id="owner_1",
        manager=manager,
        base_restart_delay=2,
        max_restart_delay=8,
        clock=clock,
    )
    return store, manager, clock, supervisor


def test_start_account_sets_degraded_until_connection_is_verified(tmp_path):
    store, manager, _, supervisor = prepare_supervisor(tmp_path)

    supervisor.start_account("account_a")

    assert manager.status("account_a") == "running"
    assert store.get_account("owner_1", "account_a")["status"] == "degraded"



def test_fast_worker_readiness_is_not_overwritten_by_supervisor(tmp_path):
    store, manager, _, supervisor = prepare_supervisor(tmp_path)

    original_start = manager.start

    def start_and_mark_online(account_id, session_path):
        original_start(account_id, session_path)
        store.set_status("owner_1", account_id, "online")

    manager.start = start_and_mark_online
    supervisor.start_account("account_a")

    assert store.get_account("owner_1", "account_a")["status"] == "online"

def test_disabled_account_cannot_be_started(tmp_path):
    store, manager, _, supervisor = prepare_supervisor(tmp_path)
    store.set_status("owner_1", "account_a", "disabled")

    with pytest.raises(PermissionError):
        supervisor.start_account("account_a")

    assert manager.status("account_a") == "not_started"


def test_worker_restart_uses_exponential_backoff(tmp_path):
    store, manager, clock, supervisor = prepare_supervisor(tmp_path)

    supervisor.start_account("account_a")
    manager.crash("account_a")

    supervisor.monitor_once()

    assert manager.status("account_a") == "not_started"
    assert store.get_account("owner_1", "account_a")["status"] == "offline"

    clock.advance(1.9)
    supervisor.monitor_once()
    assert manager.status("account_a") == "not_started"

    clock.advance(0.1)
    supervisor.monitor_once()
    assert manager.status("account_a") == "running"

    manager.crash("account_a")
    supervisor.monitor_once()

    clock.advance(3.9)
    supervisor.monitor_once()
    assert manager.status("account_a") == "not_started"

    clock.advance(0.1)
    supervisor.monitor_once()
    assert manager.status("account_a") == "running"

    assert len(manager.started) == 3


def test_disabled_account_is_not_restarted_after_worker_stops(tmp_path):
    store, manager, _, supervisor = prepare_supervisor(tmp_path)

    supervisor.start_account("account_a")
    manager.crash("account_a")
    store.set_status("owner_1", "account_a", "disabled")

    supervisor.monitor_once()

    assert manager.status("account_a") == "not_started"
    assert store.get_account("owner_1", "account_a")["status"] == "disabled"
    assert len(manager.started) == 1


def test_stop_account_disables_automatic_restart(tmp_path):
    store, manager, _, supervisor = prepare_supervisor(tmp_path)

    supervisor.start_account("account_a")
    supervisor.stop_account("account_a")

    assert manager.status("account_a") == "not_started"
    assert store.get_account("owner_1", "account_a")["status"] == "offline"

    supervisor.monitor_once()
    assert len(manager.started) == 1



def test_restart_schedule_survives_supervisor_recreation(tmp_path):
    store, manager, clock, supervisor = prepare_supervisor(tmp_path)

    supervisor.start_account("account_a")
    manager.crash("account_a")
    supervisor.monitor_once()

    saved = store.get_worker_state("account_a")
    assert saved["worker_status"] == "restarting"
    assert saved["restart_attempts"] == 1
    assert saved["next_restart_at"] == 102.0

    restored = AccountSupervisor(
        store=store,
        owner_id="owner_1",
        manager=manager,
        base_restart_delay=2,
        max_restart_delay=8,
        clock=clock,
    )

    clock.advance(2)
    restored.monitor_once()

    assert manager.status("account_a") == "running"
    assert store.get_worker_state("account_a")["worker_status"] == "running"
    assert len(manager.started) == 2


def test_stopped_worker_state_survives_supervisor_recreation(tmp_path):
    store, manager, clock, supervisor = prepare_supervisor(tmp_path)

    supervisor.start_account("account_a")
    supervisor.stop_account("account_a")

    restored = AccountSupervisor(
        store=store,
        owner_id="owner_1",
        manager=manager,
        clock=clock,
    )

    restored.monitor_once()

    assert manager.status("account_a") == "not_started"
    assert store.get_worker_state("account_a")["worker_status"] == "stopped"
    assert len(manager.started) == 1


def real_wait_worker(account_id, session_path, stop_event):
    stop_event.wait(30)


def test_supervisor_with_real_process_manager(tmp_path):
    from line_guard.workers.process_manager import AccountProcessManager

    store = PlatformStore(tmp_path / "integration.db")
    store.bootstrap_owner("owner_1")
    store.register_account(
        "owner_1",
        "account_a",
        "tenant_a",
        "Account A",
        "/sessions/account_a.json",
    )

    manager = AccountProcessManager(
        real_wait_worker,
        shutdown_timeout=2,
        start_method="spawn",
    )
    supervisor = AccountSupervisor(
        store=store,
        owner_id="owner_1",
        manager=manager,
    )

    try:
        supervisor.start_account("account_a")

        assert manager.is_running("account_a")
        assert store.get_worker_state("account_a")["worker_status"] == "running"

        supervisor.monitor_once()

        assert manager.is_running("account_a")
        assert len(manager._workers) == 1
    finally:
        manager.stop_all()


def test_supervisor_restarts_crashed_real_worker(tmp_path):
    from line_guard.workers.process_manager import AccountProcessManager

    store = PlatformStore(tmp_path / "integration.db")
    store.bootstrap_owner("owner_1")
    store.register_account(
        "owner_1",
        "account_a",
        "tenant_a",
        "Account A",
        "/sessions/account_a.json",
    )

    manager = AccountProcessManager(
        real_wait_worker,
        shutdown_timeout=2,
        start_method="spawn",
    )
    clock = FakeClock()
    supervisor = AccountSupervisor(
        store=store,
        owner_id="owner_1",
        manager=manager,
        base_restart_delay=2,
        max_restart_delay=8,
        clock=clock,
    )

    try:
        supervisor.start_account("account_a")
        first_pid = manager._workers["account_a"].process.pid

        process = manager._workers["account_a"].process
        process.terminate()
        process.join(2)

        supervisor.monitor_once()

        assert manager.status("account_a") == "not_started"
        assert store.get_worker_state("account_a")["worker_status"] == "restarting"

        clock.advance(2)
        supervisor.monitor_once()

        assert manager.is_running("account_a")
        second_pid = manager._workers["account_a"].process.pid
        assert second_pid != first_pid
        assert store.get_worker_state("account_a")["worker_status"] == "running"
    finally:
        manager.stop_all()
