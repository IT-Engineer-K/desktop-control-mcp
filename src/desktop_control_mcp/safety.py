"""Safety controller: global ESC emergency stop, fail-safe checks, and audit logging."""

from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

VK_ESCAPE = 0x1B


class EmergencyStopError(RuntimeError):
    """Raised when desktop control is halted by the user pressing ESC."""


def _is_esc_pressed_win32() -> bool:
    if sys.platform != "win32":
        return False
    state = ctypes.windll.user32.GetAsyncKeyState(VK_ESCAPE)
    return bool(state & 0x8000)


class SafetyController:
    """Monitors the ESC key globally and gates all desktop input operations."""

    def __init__(
        self,
        log_path: Path | None = None,
        on_emergency_stop: Callable[[], None] | None = None,
        poll_interval: float = 0.02,
        esc_checker: Callable[[], bool] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._emergency_stopped = False
        self._stopped_at: str | None = None
        self._action_count = 0
        self._on_emergency_stop = on_emergency_stop
        self._poll_interval = poll_interval
        self._esc_checker = esc_checker or _is_esc_pressed_win32
        self._stop_thread = threading.Event()

        default_log = Path.home() / ".desktop-control-mcp" / "audit.jsonl"
        env_log = os.environ.get("DESKTOP_CONTROL_LOG_PATH")
        self._log_path = log_path or (Path(env_log) if env_log else default_log)

        self._watcher = threading.Thread(
            target=self._watch_escape_loop,
            name="esc-emergency-stop-watcher",
            daemon=True,
        )
        self._watcher.start()

    def _watch_escape_loop(self) -> None:
        while not self._stop_thread.is_set():
            try:
                if self._esc_checker():
                    self.trigger_emergency_stop(reason="esc_key_pressed")
            except Exception:
                pass
            time.sleep(self._poll_interval)

    def trigger_emergency_stop(self, reason: str = "manual") -> None:
        callback: Callable[[], None] | None = None
        with self._lock:
            if not self._emergency_stopped:
                self._emergency_stopped = True
                self._stopped_at = datetime.now(timezone.utc).isoformat()
                callback = self._on_emergency_stop
        if callback is not None:
            try:
                callback()
            except Exception:
                pass
            self.log_action("emergency_stop", {"reason": reason})

    def resume(self) -> dict[str, Any]:
        with self._lock:
            was_stopped = self._emergency_stopped
            self._emergency_stopped = False
            self._stopped_at = None
        self.log_action("resume_control", {"was_stopped": was_stopped})
        return {"resumed": True, "was_stopped": was_stopped}

    @property
    def is_stopped(self) -> bool:
        with self._lock:
            return self._emergency_stopped

    def assert_ready(self) -> None:
        if self._esc_checker():
            self.trigger_emergency_stop(reason="esc_key_pressed")
        with self._lock:
            if self._emergency_stopped:
                raise EmergencyStopError(
                    "Desktop control is halted because ESC was pressed. "
                    "Call resume_control() after confirming it is safe to continue."
                )

    def sleep_checked(self, seconds: float, step: float = 0.02) -> None:
        deadline = time.monotonic() + max(0.0, seconds)
        while True:
            self.assert_ready()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(step, remaining))

    def log_action(self, action: str, details: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._action_count += 1
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "details": details or {},
        }
        try:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "emergency_stopped": self._emergency_stopped,
                "stopped_at": self._stopped_at,
                "action_count": self._action_count,
                "audit_log_path": str(self._log_path),
            }

    def close(self) -> None:
        self._stop_thread.set()
