"""FastMCP server exposing Windows desktop GUI control tools with ESC stop and visual overlay."""

from __future__ import annotations

import atexit
import base64
import os
from typing import Any

import pyautogui
from mcp.server.fastmcp import FastMCP
from mcp.types import ImageContent, TextContent

from .overlay import VisualOverlay
from .safety import EmergencyStopError, SafetyController
from .windows_ops import (
    capture_screenshot,
    enable_dpi_awareness,
    focus_window as win_focus_window,
    get_screen_size,
    list_windows as win_list_windows,
    smooth_drag_checked,
    smooth_move_checked,
    type_text_unicode,
    validate_hotkey,
)

enable_dpi_awareness()

_overlay_enabled = os.environ.get("DESKTOP_CONTROL_OVERLAY", "1") != "0"
overlay = VisualOverlay(enabled=_overlay_enabled)
safety = SafetyController(on_emergency_stop=overlay.show_stopped)
atexit.register(overlay.close)
atexit.register(safety.close)

mcp = FastMCP("desktop-control-mcp")


def _clamp_coords(x: int, y: int) -> tuple[int, int]:
    w, h = get_screen_size()
    cx = max(0, min(int(x), w - 1))
    cy = max(0, min(int(y), h - 1))
    return cx, cy


@mcp.tool()
def get_status() -> dict[str, Any]:
    """Return screen dimensions, ESC emergency stop state, overlay status, and audit log path."""
    w, h = get_screen_size()
    pos = pyautogui.position()
    return {
        "screen_width": w,
        "screen_height": h,
        "cursor_x": int(pos.x),
        "cursor_y": int(pos.y),
        "safety": safety.status(),
        "overlay": overlay.status(),
    }


@mcp.tool()
def resume_control() -> dict[str, Any]:
    """Clear the ESC emergency stop state after the user confirms it is safe to resume."""
    result = safety.resume()
    overlay.hide()
    return result


@mcp.tool()
def take_screenshot(max_width: int = 1280) -> list[ImageContent | TextContent]:
    """Capture the primary desktop screen and return an image plus actual screen coordinate metadata."""
    png_bytes, meta = capture_screenshot(max_width=max_width)
    safety.log_action("take_screenshot", meta)
    b64_png = base64.b64encode(png_bytes).decode("ascii")
    return [
        ImageContent(type="image", data=b64_png, mimeType="image/png"),
        TextContent(
            type="text",
            text=(
                f"Screen: {meta['screen_width']}x{meta['screen_height']} "
                f"(returned image: {meta['image_width']}x{meta['image_height']}, "
                f"scale={meta['scale_factor']}). "
                "Pass actual screen coordinates (0..screen_width-1, 0..screen_height-1) to mouse tools."
            ),
        ),
    ]


@mcp.tool()
def list_windows() -> list[dict[str, Any]]:
    """List visible top-level windows with titles, coordinates, and active status."""
    windows = win_list_windows()
    safety.log_action("list_windows", {"count": len(windows)})
    return windows


@mcp.tool()
def focus_window(title_substring: str) -> dict[str, Any]:
    """Bring the first visible window matching title_substring to the foreground."""
    safety.assert_ready()
    overlay.show_active(f"focus: {title_substring}")
    res = win_focus_window(title_substring)
    safety.log_action("focus_window", {"query": title_substring, "result": res})
    return res


@mcp.tool()
def mouse_move(x: int, y: int, duration: float = 0.35) -> dict[str, Any]:
    """Move the mouse cursor smoothly along a curve to (x, y). Press ESC at any time to stop."""
    cx, cy = _clamp_coords(x, y)
    overlay.show_active(f"move ({cx}, {cy})")
    smooth_move_checked(
        cx,
        cy,
        max(0.0, min(duration, 3.0)),
        safety,
        on_step=overlay.update_cursor,
    )
    safety.log_action("mouse_move", {"x": cx, "y": cy})
    return {"x": cx, "y": cy}


@mcp.tool()
def mouse_click(
    x: int,
    y: int,
    button: str = "left",
    clicks: int = 1,
    move_duration: float = 0.3,
) -> dict[str, Any]:
    """Move smoothly along a curve to (x, y) and click. button: 'left' | 'right' | 'middle'."""
    if button not in {"left", "right", "middle"}:
        raise ValueError("button must be 'left', 'right', or 'middle'.")
    clicks = max(1, min(int(clicks), 3))
    cx, cy = _clamp_coords(x, y)
    overlay.show_active(f"{button} click ({cx}, {cy})")
    smooth_move_checked(
        cx,
        cy,
        max(0.0, min(move_duration, 2.0)),
        safety,
        on_step=overlay.update_cursor,
    )
    safety.assert_ready()
    overlay.show_click(cx, cy)
    pyautogui.click(x=cx, y=cy, clicks=clicks, button=button)
    safety.log_action("mouse_click", {"x": cx, "y": cy, "button": button, "clicks": clicks})
    return {"x": cx, "y": cy, "button": button, "clicks": clicks}


@mcp.tool()
def mouse_drag(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    duration: float = 0.4,
    button: str = "left",
) -> dict[str, Any]:
    """Drag smoothly along a curve from (start_x, start_y) to (end_x, end_y)."""
    if button not in {"left", "right", "middle"}:
        raise ValueError("button must be 'left', 'right', or 'middle'.")
    sx, sy = _clamp_coords(start_x, start_y)
    ex, ey = _clamp_coords(end_x, end_y)
    overlay.show_active(f"drag ({sx},{sy})->({ex},{ey})")
    smooth_drag_checked(
        sx,
        sy,
        ex,
        ey,
        max(0.08, min(duration, 3.0)),
        button,
        safety,
        on_step=overlay.update_cursor,
    )
    safety.log_action(
        "mouse_drag",
        {"start_x": sx, "start_y": sy, "end_x": ex, "end_y": ey, "button": button},
    )
    return {"start_x": sx, "start_y": sy, "end_x": ex, "end_y": ey}


@mcp.tool()
def mouse_scroll(clicks: int, x: int | None = None, y: int | None = None) -> dict[str, Any]:
    """Scroll vertically (positive = up, negative = down), optionally moving to (x, y) first."""
    safety.assert_ready()
    if x is not None and y is not None:
        cx, cy = _clamp_coords(x, y)
        overlay.show_active(f"scroll {clicks} @ ({cx},{cy})")
        smooth_move_checked(cx, cy, 0.2, safety, on_step=overlay.update_cursor)
        pyautogui.scroll(int(clicks), x=cx, y=cy)
    else:
        overlay.show_active(f"scroll {clicks}")
        pyautogui.scroll(int(clicks))
    safety.log_action("mouse_scroll", {"clicks": int(clicks), "x": x, "y": y})
    return {"clicks": int(clicks), "x": x, "y": y}


@mcp.tool()
def type_text(text: str, press_enter: bool = False) -> dict[str, Any]:
    """Type text (supports Japanese/Unicode via clipboard restoration). Audit log stores length only."""
    safety.assert_ready()
    overlay.show_active(f"type ({len(text)} chars)")
    type_text_unicode(text, press_enter=press_enter, safety=safety)
    # Log length only to avoid persisting sensitive inputs in local audit logs.
    safety.log_action("type_text", {"length": len(text), "press_enter": press_enter})
    return {"typed_length": len(text), "press_enter": press_enter}


@mcp.tool()
def press_hotkey(keys: list[str]) -> dict[str, Any]:
    """Press a key combination such as ['ctrl', 'c'] or ['alt', 'tab']. Dangerous OS hotkeys are blocked."""
    normalized = validate_hotkey(keys)
    safety.assert_ready()
    overlay.show_active(f"hotkey {'+'.join(normalized)}")
    pyautogui.hotkey(*normalized)
    safety.log_action("press_hotkey", {"keys": normalized})
    return {"keys": normalized}


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
