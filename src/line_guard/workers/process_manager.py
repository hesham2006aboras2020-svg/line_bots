"""Independent process lifecycle management with OS-level account locks."""

from dataclasses import dataclass
import json
import os
import signal
import hashlib
import multiprocessing
from multiprocessing.process import BaseProcess
from pathlib import Path
import time
from typing import Callable

import fcntl

from line_guard.workers.control_socket import (
    WorkerControlServer,
    request_worker_stop,
)


WorkerTarget = Callable[[str, str, object], None]


def read_process_identity(pid: int) -> dict | None:
    """Read a Linux process identity without relying on PID alone."""
    if pid <= 0:
        return None

    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        fields = stat[stat.rfind(")") + 2:].split()

        return {
            "pid": pid,
            "state": fields[0],
            "start_time": fields[19],
            "boot_id": Path(
                "/proc/sys/kernel/random/boot_id"
            ).read_text().strip(),
        }
    except (OSError, IndexError, ValueError):
        return None


def _locked_worker_entry(
    worker_target,
    account_id,
    session_path,
    stop_event,
    lock_path,
    control_socket_path,
    acquired_event,
):
    """Acquire an exclusive OS lock before running an account worker."""
    with open(lock_path, "a+") as lock_file:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return

        identity = read_process_identity(os.getpid())
        if identity is None:
            return

        metadata = {
            "account_id": account_id,
            **identity,
        }

        lock_file.seek(0)
        lock_file.truncate()
        json.dump(metadata, lock_file)
        lock_file.flush()
        os.fsync(lock_file.fileno())

        def handle_sigterm(signum, frame):
            raise SystemExit(0)

        previous_handler = signal.signal(
            signal.SIGTERM,
            handle_sigterm,
        )
        control_server = WorkerControlServer(
            control_socket_path,
            stop_event,
        )
        try:
            control_server.start()
            acquired_event.set()
            worker_target(account_id, session_path, stop_event)
        finally:
            control_server.close()
            signal.signal(signal.SIGTERM, previous_handler)


@dataclass
class WorkerRecord:
    account_id: str
    session_path: str
    process: BaseProcess
    stop_event: object


class AccountProcessManager:
    """Run each bot account in an independently stoppable process."""

    def __init__(
        self,
        worker_target: WorkerTarget,
        shutdown_timeout: float = 5.0,
        start_method: str = "spawn",
        lock_directory: str | Path = "data/worker-locks",
        startup_timeout: float = 5.0,
    ) -> None:
        if shutdown_timeout <= 0:
            raise ValueError("Shutdown timeout must be positive.")
        if startup_timeout <= 0:
            raise ValueError("Startup timeout must be positive.")

        self._context = multiprocessing.get_context(start_method)
        self._worker_target = worker_target
        self._shutdown_timeout = shutdown_timeout
        self._startup_timeout = startup_timeout
        self._lock_directory = Path(lock_directory).expanduser().resolve()
        self._lock_directory.mkdir(parents=True, exist_ok=True)
        self._workers: dict[str, WorkerRecord] = {}

    def _lock_path(self, account_id: str) -> Path:
        digest = hashlib.sha256(account_id.encode("utf-8")).hexdigest()
        return self._lock_directory / f"{digest}.lock"

    def _control_socket_path(self, account_id: str) -> str:
        digest = hashlib.sha256(account_id.encode("utf-8")).hexdigest()
        return "\0line_guard_" + digest

    def start(self, account_id: str, session_path: str) -> None:
        if not account_id.strip() or not session_path.strip():
            raise ValueError("Account ID and session path are required.")

        existing = self._workers.get(account_id)
        if existing is not None:
            if existing.process.is_alive():
                raise RuntimeError("Account worker is already running.")
            self._release(existing)
            del self._workers[account_id]

        stop_event = self._context.Event()
        acquired_event = self._context.Event()
        lock_path = self._lock_path(account_id)

        process = self._context.Process(
            target=_locked_worker_entry,
            args=(
                self._worker_target,
                account_id,
                session_path,
                stop_event,
                str(lock_path),
                str(self._control_socket_path(account_id)),
                acquired_event,
            ),
            name=f"line-account-{account_id}",
        )

        process.start()

        deadline = time.monotonic() + self._startup_timeout

        while (
            process.is_alive()
            and not acquired_event.is_set()
            and time.monotonic() < deadline
        ):
            process.join(0.05)

        if not acquired_event.is_set():
            if process.is_alive():
                process.terminate()
                process.join(self._shutdown_timeout)

            if process.is_alive():
                raise RuntimeError("Account worker failed to stop after startup failure.")

            if process.pid is not None:
                process.close()

            raise RuntimeError(
                "Account lock is already held or worker failed during startup."
            )

        self._workers[account_id] = WorkerRecord(
            account_id=account_id,
            session_path=session_path,
            process=process,
            stop_event=stop_event,
        )

    def _read_external_worker_identity(self, account_id: str) -> dict | None:
        """Read and verify the identity recorded by an external worker."""
        lock_path = self._lock_path(account_id)

        try:
            metadata = json.loads(lock_path.read_text())
        except (OSError, json.JSONDecodeError):
            return None

        if metadata.get("account_id") != account_id:
            return None

        pid = metadata.get("pid")
        if not isinstance(pid, int) or pid <= 0:
            return None

        current = read_process_identity(pid)
        if current is None or current["state"] in {"Z", "X"}:
            return None

        if (
            current["start_time"] != metadata.get("start_time")
            or current["boot_id"] != metadata.get("boot_id")
        ):
            return None

        return metadata

    def _is_locked_by_external_worker(self, account_id: str) -> bool:
        lock_path = self._lock_path(account_id)

        with open(lock_path, "a+") as lock_file:
            try:
                fcntl.flock(
                    lock_file.fileno(),
                    fcntl.LOCK_EX | fcntl.LOCK_NB,
                )
            except BlockingIOError:
                return True

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            return False

    def is_running(self, account_id: str) -> bool:
        return self.status(account_id) == "running"

    def status(self, account_id: str) -> str:
        record = self._workers.get(account_id)

        if record is not None:
            if record.process.is_alive():
                return "running"
            return "stopped"

        if self._is_locked_by_external_worker(account_id):
            if self._read_external_worker_identity(account_id) is not None:
                return "running"
            return "unknown"

        return "not_started"

    def stop(self, account_id: str) -> None:
        record = self._workers.get(account_id)

        if record is None:
            return

        if record.process.is_alive():
            socket_path = self._control_socket_path(account_id)

            if not request_worker_stop(socket_path):
                record.stop_event.set()

        record.process.join(self._shutdown_timeout)

        if record.process.is_alive():
            record.process.terminate()
            record.process.join(self._shutdown_timeout)

        if record.process.is_alive() and hasattr(record.process, "kill"):
            record.process.kill()
            record.process.join(self._shutdown_timeout)

        if record.process.is_alive():
            raise RuntimeError("Account worker could not be stopped.")

        self._release(record)
        del self._workers[account_id]

    def stop_external(self, account_id: str) -> None:
        """Stop an account worker owned by another manager instance."""
        if account_id in self._workers:
            self.stop(account_id)
            return

        state = self.status(account_id)
        if state == "not_started":
            return
        if state != "running":
            raise RuntimeError(
                f"Cannot safely stop external worker: status is {state}."
            )

        socket_path = self._control_socket_path(account_id)

        if not request_worker_stop(socket_path):
            if self.status(account_id) == "not_started":
                return
            raise RuntimeError(
                "Could not send stop request to the external worker."
            )

        deadline = time.monotonic() + self._shutdown_timeout
        while time.monotonic() < deadline:
            if self.status(account_id) == "not_started":
                return
            time.sleep(0.05)

        raise RuntimeError(
            "External account worker did not release its lock in time."
        )

    def stop_all(self) -> None:
        errors = []

        for account_id in tuple(self._workers):
            try:
                self.stop(account_id)
            except Exception as exc:
                errors.append((account_id, exc))

        if errors:
            failed = ", ".join(account_id for account_id, _ in errors)
            raise RuntimeError(f"Failed to stop account workers: {failed}")

    @staticmethod
    def _release(record: WorkerRecord) -> None:
        if record.process.pid is not None:
            record.process.close()
