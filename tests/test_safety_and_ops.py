"""Unit tests for safety controller, ESC emergency stop, hotkey validation, and screen/window helpers."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from desktop_control_mcp.overlay import VisualOverlay
from desktop_control_mcp.safety import EmergencyStopError, SafetyController
from desktop_control_mcp.windows_ops import (
    capture_screenshot,
    generate_curved_path,
    list_windows,
    validate_hotkey,
)


def test_esc_emergency_stop_and_resume(tmp_path: Path) -> None:
    esc_state = {"pressed": False}
    stopped_cb_called = {"count": 0}
    log_file = tmp_path / "audit.jsonl"

    safety = SafetyController(
        log_path=log_file,
        on_emergency_stop=lambda: stopped_cb_called.__setitem__("count", stopped_cb_called["count"] + 1),
        poll_interval=0.01,
        esc_checker=lambda: esc_state["pressed"],
    )
    try:
        # Initially ready
        safety.assert_ready()
        assert not safety.is_stopped

        # Simulate ESC press
        esc_state["pressed"] = True
        time.sleep(0.05)
        assert safety.is_stopped
        assert stopped_cb_called["count"] == 1

        # Subsequent actions must raise EmergencyStopError
        esc_state["pressed"] = False
        with pytest.raises(EmergencyStopError):
            safety.assert_ready()

        # Resume clears the lock
        res = safety.resume()
        assert res == {"resumed": True, "was_stopped": True}
        assert not safety.is_stopped
        safety.assert_ready()

        # Audit log recorded both events
        lines = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
        actions = [entry["action"] for entry in lines]
        assert "emergency_stop" in actions
        assert "resume_control" in actions
    finally:
        safety.close()


def test_validate_hotkey_blocks_dangerous_combos() -> None:
    assert validate_hotkey(["Ctrl", "C"]) == ["ctrl", "c"]
    with pytest.raises(ValueError):
        validate_hotkey(["ctrl", "alt", "delete"])
    with pytest.raises(ValueError):
        validate_hotkey(["win", "l"])
    with pytest.raises(ValueError):
        validate_hotkey([])


def test_capture_screenshot_and_list_windows() -> None:
    png_bytes, meta = capture_screenshot(max_width=640)
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert meta["screen_width"] > 0
    assert meta["screen_height"] > 0
    assert meta["image_width"] <= 640

    windows = list_windows()
    assert isinstance(windows, list)


def test_mcp_take_screenshot_tool_serialization() -> None:
    import asyncio
    from desktop_control_mcp import server

    result = asyncio.run(server.mcp.call_tool("take_screenshot", {"max_width": 640}))
    assert result is not None


def test_generate_curved_path_arcs_and_clamps() -> None:
    pts = generate_curved_path(100, 100, 700, 100, steps=30, screen_w=1920, screen_h=1080)
    assert len(pts) == 30
    assert pts[-1] == (700, 100)
    # Midpoint must deviate from y=100 (curved arc) while staying in screen bounds
    mid_y = pts[len(pts) // 2][1]
    assert abs(mid_y - 100) > 10
    assert all(0 <= x < 1920 and 0 <= y < 1080 for x, y in pts)


def test_overlay_lifecycle_non_blocking() -> None:
    ov = VisualOverlay(enabled=True, idle_hide_seconds=0.3)
    try:
        ov.show_active("test click (100, 100)")
        ov.update_cursor(200, 200)
        ov.show_click(200, 200)
        time.sleep(0.15)
        st = ov.status()
        assert st["last_label"] == "test click (100, 100)"
        ov.show_stopped()
        time.sleep(0.15)
        ov.hide()
    finally:
        ov.close()
