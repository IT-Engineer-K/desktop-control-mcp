"""Windows DPI-aware screen capture, window management, and ESC-interruptible input helpers."""

from __future__ import annotations

import ctypes
import io
import sys
import time
from typing import Any

import mss
import pyautogui
import pyperclip
from PIL import Image

from .safety import SafetyController

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.0

BLOCKED_HOTKEYS: set[frozenset[str]] = {
    frozenset({"ctrl", "alt", "delete"}),
    frozenset({"ctrl", "alt", "del"}),
    frozenset({"win", "l"}),
}


def enable_dpi_awareness() -> None:
    """Make process DPI-aware so screenshot pixels match mouse coordinates 1:1 on Windows."""
    if sys.platform != "win32":
        return
    try:
        # Per-monitor DPI aware v2 (-4)
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def get_screen_size() -> tuple[int, int]:
    size = pyautogui.size()
    return int(size.width), int(size.height)


def capture_screenshot(max_width: int = 1280) -> tuple[bytes, dict[str, Any]]:
    """Capture the primary monitor as PNG bytes and return coordinate metadata."""
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.rgb)

    orig_w, orig_h = img.size
    scale = 1.0
    if max_width > 0 and orig_w > max_width:
        scale = max_width / float(orig_w)
        new_h = max(1, int(orig_h * scale))
        img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    meta = {
        "screen_width": orig_w,
        "screen_height": orig_h,
        "image_width": img.size[0],
        "image_height": img.size[1],
        "scale_factor": round(scale, 4),
    }
    return buf.getvalue(), meta


def list_windows() -> list[dict[str, Any]]:
    """List visible top-level windows with titles and screen rectangles."""
    if sys.platform != "win32":
        return []
    import win32gui

    active_hwnd = win32gui.GetForegroundWindow()
    windows: list[dict[str, Any]] = []

    def _enum_cb(hwnd: int, _: Any) -> bool:
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd).strip()
        if not title:
            return True
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        width = right - left
        height = bottom - top
        if width <= 0 or height <= 0:
            return True
        windows.append(
            {
                "title": title,
                "left": left,
                "top": top,
                "width": width,
                "height": height,
                "is_active": hwnd == active_hwnd,
            }
        )
        return True

    win32gui.EnumWindows(_enum_cb, None)
    return windows


def focus_window(title_substring: str) -> dict[str, Any]:
    """Bring the first visible window whose title contains title_substring to the foreground."""
    if sys.platform != "win32":
        return {"focused": False, "reason": "unsupported_platform"}
    import win32con
    import win32gui

    target = title_substring.lower()
    matched: list[tuple[int, str]] = []

    def _enum_cb(hwnd: int, _: Any) -> bool:
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd).strip()
        if title and target in title.lower():
            matched.append((hwnd, title))
            return False
        return True

    try:
        win32gui.EnumWindows(_enum_cb, None)
    except Exception:
        pass

    if not matched:
        return {"focused": False, "reason": f"No visible window matching '{title_substring}'."}

    hwnd, title = matched[0]
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        # Windows restricts SetForegroundWindow from background processes;
        # sending a benign ALT key press unlocks foreground switching.
        user32 = ctypes.windll.user32
        user32.keybd_event(0x12, 0, 0, 0)  # VK_MENU down
        user32.keybd_event(0x12, 0, 2, 0)  # VK_MENU up
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        win32gui.SetForegroundWindow(hwnd)
    return {"focused": True, "title": title}


def smooth_move_checked(
    x: int,
    y: int,
    duration: float,
    safety: SafetyController,
) -> None:
    """Move mouse cursor in small steps while checking ESC on every step."""
    safety.assert_ready()
    start_x, start_y = pyautogui.position()
    steps = max(1, int(max(0.0, duration) / 0.02))
    step_delay = duration / steps if duration > 0 else 0.0

    for i in range(1, steps + 1):
        safety.assert_ready()
        ratio = i / steps
        cur_x = int(round(start_x + (x - start_x) * ratio))
        cur_y = int(round(start_y + (y - start_y) * ratio))
        pyautogui.moveTo(cur_x, cur_y)
        if step_delay > 0:
            safety.sleep_checked(step_delay)


def smooth_drag_checked(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    duration: float,
    button: str,
    safety: SafetyController,
) -> None:
    """Drag mouse from start to end while releasing button immediately if ESC is pressed."""
    smooth_move_checked(start_x, start_y, 0.1, safety)
    safety.assert_ready()
    pyautogui.mouseDown(x=start_x, y=start_y, button=button)
    try:
        steps = max(1, int(max(0.05, duration) / 0.02))
        step_delay = duration / steps if duration > 0 else 0.0
        for i in range(1, steps + 1):
            safety.assert_ready()
            ratio = i / steps
            cur_x = int(round(start_x + (end_x - start_x) * ratio))
            cur_y = int(round(start_y + (end_y - start_y) * ratio))
            pyautogui.moveTo(cur_x, cur_y)
            if step_delay > 0:
                safety.sleep_checked(step_delay)
    finally:
        pyautogui.mouseUp(button=button)


def type_text_unicode(text: str, press_enter: bool, safety: SafetyController) -> None:
    """Type text reliably via clipboard paste (avoids Japanese/CJK IME mangling) and restore prior clipboard."""
    safety.assert_ready()
    previous_clip = None
    try:
        previous_clip = pyperclip.paste()
    except Exception:
        pass
    pyperclip.copy(text)
    try:
        safety.assert_ready()
        pyautogui.hotkey("ctrl", "v")
        safety.sleep_checked(0.08)
    finally:
        if previous_clip is not None:
            try:
                pyperclip.copy(previous_clip)
            except Exception:
                pass

    if press_enter:
        safety.assert_ready()
        pyautogui.press("enter")


def validate_hotkey(keys: list[str]) -> list[str]:
    normalized = [k.strip().lower() for k in keys if k and k.strip()]
    if not normalized:
        raise ValueError("keys must contain at least one key name.")
    if frozenset(normalized) in BLOCKED_HOTKEYS:
        raise ValueError(f"Hotkey {normalized} is blocked for safety.")
    return normalized
