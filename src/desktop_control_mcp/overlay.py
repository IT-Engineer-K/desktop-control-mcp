"""Click-through topmost visual overlay showing when AI desktop control is active."""

from __future__ import annotations

import ctypes
import queue
import sys
import threading
import time
from typing import Any

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

BORDER_THICKNESS = 4
TRANSPARENT_KEY = "#ff00ff"


def _apply_click_through(hwnd: int) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    user32 = ctypes.windll.user32
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    new_style = (
        style
        | WS_EX_LAYERED
        | WS_EX_TRANSPARENT
        | WS_EX_TOPMOST
        | WS_EX_TOOLWINDOW
        | WS_EX_NOACTIVATE
    )
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)


class VisualOverlay:
    """Shows a non-intrusive click-through border and badge while AI operates the mouse/keyboard."""

    def __init__(self, enabled: bool = True, idle_hide_seconds: float = 2.5) -> None:
        self._enabled = enabled and (sys.platform == "win32")
        self._idle_hide_seconds = idle_hide_seconds
        self._cmd_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._active = False
        self._last_label = ""

        if self._enabled:
            self._thread = threading.Thread(
                target=self._run_tk_loop,
                name="desktop-control-overlay",
                daemon=True,
            )
            self._thread.start()
            self._ready.wait(timeout=2.0)

    def show_active(self, action_label: str) -> None:
        self._active = True
        self._last_label = action_label
        if self._enabled:
            self._cmd_queue.put(("active", action_label))

    def show_stopped(self) -> None:
        self._active = False
        self._last_label = "ESCで緊急停止しました"
        if self._enabled:
            self._cmd_queue.put(("stopped", self._last_label))

    def hide(self) -> None:
        self._active = False
        if self._enabled:
            self._cmd_queue.put(("hide", None))

    def close(self) -> None:
        self._active = False
        if self._enabled:
            self._cmd_queue.put(("close", None))
            if self._thread is not None and self._thread.is_alive():
                self._thread.join(timeout=1.5)

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self._enabled,
            "visible": self._active,
            "last_label": self._last_label,
        }

    def _run_tk_loop(self) -> None:
        try:
            import tkinter as tk
        except Exception:
            self._enabled = False
            self._ready.set()
            return

        try:
            root = tk.Tk()
            root.withdraw()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-alpha", 0.88)
            root.attributes("-transparentcolor", TRANSPARENT_KEY)
            root.configure(bg=TRANSPARENT_KEY)

            screen_w = root.winfo_screenwidth()
            screen_h = root.winfo_screenheight()
            root.geometry(f"{screen_w}x{screen_h}+0+0")

            canvas = tk.Canvas(
                root,
                width=screen_w,
                height=screen_h,
                bg=TRANSPARENT_KEY,
                highlightthickness=0,
            )
            canvas.pack(fill="both", expand=True)

            border_rects = [
                canvas.create_rectangle(0, 0, screen_w, BORDER_THICKNESS, fill="#2563EB", outline=""),
                canvas.create_rectangle(0, screen_h - BORDER_THICKNESS, screen_w, screen_h, fill="#2563EB", outline=""),
                canvas.create_rectangle(0, 0, BORDER_THICKNESS, screen_h, fill="#2563EB", outline=""),
                canvas.create_rectangle(screen_w - BORDER_THICKNESS, 0, screen_w, screen_h, fill="#2563EB", outline=""),
            ]

            badge_w = 340
            badge_h = 34
            badge_x1 = screen_w - badge_w - 16
            badge_y1 = 14
            badge_bg = canvas.create_rectangle(
                badge_x1,
                badge_y1,
                badge_x1 + badge_w,
                badge_y1 + badge_h,
                fill="#1E3A8A",
                outline="#60A5FA",
                width=2,
            )
            badge_text = canvas.create_text(
                badge_x1 + badge_w // 2,
                badge_y1 + badge_h // 2,
                text="● AI操作中 (ESCで停止)",
                fill="#FFFFFF",
                font=("Yu Gothic UI", 10, "bold"),
            )

            root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
            _apply_click_through(hwnd)
            self._ready.set()

            hide_at: float | None = None

            def poll_commands() -> None:
                nonlocal hide_at
                while True:
                    try:
                        cmd, payload = self._cmd_queue.get_nowait()
                    except queue.Empty:
                        break

                    if cmd == "close":
                        root.quit()
                        return
                    if cmd == "hide":
                        root.withdraw()
                        hide_at = None
                    elif cmd == "active":
                        for r in border_rects:
                            canvas.itemconfig(r, fill="#2563EB")
                        canvas.itemconfig(badge_bg, fill="#1E3A8A", outline="#60A5FA")
                        label = str(payload)[:28]
                        canvas.itemconfig(badge_text, text=f"● AI操作中: {label} [ESC停止]")
                        root.deiconify()
                        _apply_click_through(hwnd)
                        hide_at = time.monotonic() + self._idle_hide_seconds
                    elif cmd == "stopped":
                        for r in border_rects:
                            canvas.itemconfig(r, fill="#D97706")
                        canvas.itemconfig(badge_bg, fill="#92400E", outline="#FBBF24")
                        canvas.itemconfig(badge_text, text="■ ESCで緊急停止しました")
                        root.deiconify()
                        _apply_click_through(hwnd)
                        hide_at = time.monotonic() + 2.0

                if hide_at is not None and time.monotonic() >= hide_at:
                    root.withdraw()
                    hide_at = None
                    self._active = False

                root.after(40, poll_commands)

            root.after(40, poll_commands)
            root.mainloop()
            try:
                root.destroy()
            except Exception:
                pass
            if getattr(tk, "_default_root", None) is root:
                tk._default_root = None
            del canvas
            del root
        except Exception:
            self._enabled = False
            self._ready.set()
