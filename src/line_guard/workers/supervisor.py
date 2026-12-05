"""Central lifecycle supervisor for independent LINE account workers."""

import time
from typing import Callable

from ..platform_store import PlatformStore
from .process_manager import AccountProcessManager


class AccountSupervisor:
    def __init__(
        self,
        store: PlatformStore,
        owner_id: str,
        manager: AccountProcessManager,
        base_restart_delay: float = 2.0,
        max_restart_delay: float = 60.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not owner_id.strip():
            raise ValueError("Platform owner ID is required.")
        if base_restart_delay <= 0:
            raise ValueError("Base restart delay must be positive.")
        if max_restart_delay < base_restart_delay:
            raise ValueError("Maximum restart delay must be >= base delay.")

        self.store = store
        self.owner_id = owner_id
        self.manager = manager
        self.base_restart_delay = base_restart_delay
        self.max_restart_delay = max_restart_delay
        self.clock = clock

        self._managed: set[str] = set()
        self._restart_attempts: dict[str, int] = {}
        self._retry_at: dict[str, float] = {}

        self._restore_state()

    def _restore_state(self) -> None:
        """Restore pending restarts after a supervisor process restart."""
        now = self.clock()

        for account in self.store.list_accounts(self.owner_id):
            account_id = account["account_id"]
            state = self.store.get_worker_state(account_id)

            if account["status"] == "disabled":
                continue

            attempts = state["restart_attempts"]
            worker_status = state["worker_status"]

            if worker_status == "restarting":
                retry_at = state["next_restart_at"]
                if retry_at is None:
                    retry_at = now + self.base_restart_delay

                self._restart_attempts[account_id] = attempts
                self._retry_at[account_id] = retry_at

            elif worker_status == "running":
                attempts += 1
                retry_at = now + self._delay_for(attempts)

                self._restart_attempts[account_id] = attempts
                self._retry_at[account_id] = retry_at

                self.store.save_worker_state(
                    account_id,
                    "restarting",
                    attempts,
                    retry_at,
                )
                self.store.set_status(
                    self.owner_id, account_id, "offline"
                )

    def _delay_for(self, attempts: int) -> float:
        return min(
            self.base_restart_delay * (2 ** (attempts - 1)),
            self.max_restart_delay,
        )

    def start_account(self, account_id: str) -> None:
        account = self.store.get_account(self.owner_id, account_id)

        if account["status"] == "disabled":
            raise PermissionError("Disabled account cannot be started.")

        if not account["session_path"]:
            raise ValueError("Account session path is not configured.")

        self.manager.start(account_id, account["session_path"])
        self._managed.add(account_id)
        self._restart_attempts.pop(account_id, None)
        self._retry_at.pop(account_id, None)

        self.store.save_worker_state(account_id, "running")
        self.store.set_status(self.owner_id, account_id, "degraded")

    def start_all(self) -> None:
        for account in self.store.list_accounts(self.owner_id):
            if account["status"] == "disabled":
                continue
            if account["account_id"] in self._managed:
                continue
            self.start_account(account["account_id"])

    def stop_account(self, account_id: str) -> None:
        account = self.store.get_account(self.owner_id, account_id)

        self.manager.stop(account_id)
        self._managed.discard(account_id)
        self._restart_attempts.pop(account_id, None)
        self._retry_at.pop(account_id, None)

        self.store.save_worker_state(account_id, "stopped")

        if account["status"] != "disabled":
            self.store.set_status(self.owner_id, account_id, "offline")

    def monitor_once(self) -> None:
        now = self.clock()

        for account_id in tuple(self._managed):
            if self.manager.status(account_id) != "stopped":
                continue

            self.manager.stop(account_id)
            account = self.store.get_account(self.owner_id, account_id)

            if account["status"] == "disabled":
                self._managed.discard(account_id)
                self._retry_at.pop(account_id, None)
                self.store.save_worker_state(account_id, "stopped")
                continue

            self.store.set_status(self.owner_id, account_id, "offline")

            attempts = self._restart_attempts.get(account_id, 0) + 1
            delay = self._delay_for(attempts)
            retry_at = now + delay

            self._restart_attempts[account_id] = attempts
            self._retry_at[account_id] = retry_at

            self.store.save_worker_state(
                account_id,
                "restarting",
                attempts,
                retry_at,
            )

        self._restart_due(now)

    def _restart_due(self, now: float) -> None:
        for account_id, retry_at in tuple(self._retry_at.items()):
            if now < retry_at:
                continue

            account = self.store.get_account(self.owner_id, account_id)

            if account["status"] == "disabled":
                self._managed.discard(account_id)
                self._retry_at.pop(account_id, None)
                self.store.save_worker_state(account_id, "stopped")
                continue

            try:
                self.manager.start(account_id, account["session_path"])
            except Exception:
                attempts = self._restart_attempts.get(account_id, 1) + 1
                delay = self._delay_for(attempts)
                next_retry = now + delay

                self._restart_attempts[account_id] = attempts
                self._retry_at[account_id] = next_retry

                self.store.save_worker_state(
                    account_id,
                    "restarting",
                    attempts,
                    next_retry,
                )
                continue

            self._managed.add(account_id)
            self._retry_at.pop(account_id, None)

            self.store.save_worker_state(
                account_id,
                "running",
                self._restart_attempts.get(account_id, 0),
            )
            self.store.set_status(
                self.owner_id, account_id, "degraded"
            )

    def run_forever(self, stop_event, poll_interval: float = 1.0) -> None:
        if poll_interval <= 0:
            raise ValueError("Poll interval must be positive.")

        while not stop_event.is_set():
            self.monitor_once()
            stop_event.wait(poll_interval)
