"""Click-through topmost visual overlay showing AI activity, pointer halo, and click ripples."""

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
TRAIL_MAX_POINTS = 10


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
    """Shows a click-through border, badge, AI pointer halo, and click ripple while operating."""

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

    def update_cursor(self, x: int, y: int) -> None:
        if self._enabled:
            self._cmd_queue.put(("cursor", (int(x), int(y))))

    def reset_trail(self) -> None:
        if self._enabled:
            self._cmd_queue.put(("reset_trail", None))

    def show_click(self, x: int, y: int) -> None:
        if self._enabled:
            self._cmd_queue.put(("click", (int(x), int(y))))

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
            root.attributes("-alpha", 0.90)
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

            # AI pointer halo + motion trail + click ripple (hidden off-screen initially)
            trail_line = canvas.create_line(
                -100, -100, -100, -100,
                fill="#38BDF8",
                width=3,
                smooth=True,
                capstyle="round",
                state="hidden",
            )
            pointer_outer = canvas.create_oval(
                -100, -100, -100, -100,
                outline="#38BDF8",
                width=3,
                state="hidden",
            )
            pointer_inner = canvas.create_oval(
                -100, -100, -100, -100,
                outline="#2563EB",
                width=2,
                state="hidden",
            )
            pointer_tag = canvas.create_text(
                -100, -100,
                text="AI",
                fill="#38BDF8",
                font=("Segoe UI", 8, "bold"),
                state="hidden",
            )
            click_ripple = canvas.create_oval(
                -100, -100, -100, -100,
                outline="#22D3EE",
                width=3,
                state="hidden",
            )

            root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
            _apply_click_through(hwnd)
            self._ready.set()

            hide_at: float | None = None
            trail_points: list[tuple[int, int]] = []
            ripple_state: dict[str, Any] = {"active": False, "x": 0, "y": 0, "r": 10}

            def clear_pointer() -> None:
                trail_points.clear()
                canvas.itemconfig(trail_line, state="hidden")
                canvas.itemconfig(pointer_outer, state="hidden")
                canvas.itemconfig(pointer_inner, state="hidden")
                canvas.itemconfig(pointer_tag, state="hidden")
                canvas.itemconfig(click_ripple, state="hidden")
                ripple_state["active"] = False

            def poll_commands() -> None:
                nonlocal hide_at
                latest_cursor: tuple[int, int] | None = None

                while True:
                    try:
                        cmd, payload = self._cmd_queue.get_nowait()
                    except queue.Empty:
                        break

                    if cmd == "close":
                        root.quit()
                        return
                    if cmd == "hide":
                        clear_pointer()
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
                    elif cmd == "cursor":
                        latest_cursor = payload
                    elif cmd == "reset_trail":
                        trail_points.clear()
                        canvas.itemconfig(trail_line, state="hidden")
                    elif cmd == "click":
                        cx, cy = payload
                        ripple_state.update({"active": True, "x": cx, "y": cy, "r": 12})
                        canvas.itemconfig(click_ripple, state="normal")
                        hide_at = time.monotonic() + self._idle_hide_seconds
                    elif cmd == "stopped":
                        clear_pointer()
                        for r in border_rects:
                            canvas.itemconfig(r, fill="#D97706")
                        canvas.itemconfig(badge_bg, fill="#92400E", outline="#FBBF24")
                        canvas.itemconfig(badge_text, text="■ ESCで緊急停止しました")
                        root.deiconify()
                        _apply_click_through(hwnd)
                        hide_at = time.monotonic() + 2.0

                if latest_cursor is not None:
                    cx, cy = latest_cursor
                    trail_points.append((cx, cy))
                    if len(trail_points) > TRAIL_MAX_POINTS:
                        del trail_points[:-TRAIL_MAX_POINTS]

                    canvas.coords(pointer_outer, cx - 18, cy - 18, cx + 18, cy + 18)
                    canvas.coords(pointer_inner, cx - 10, cy - 10, cx + 10, cy + 10)
                    canvas.coords(pointer_tag, cx + 24, cy - 18)
                    canvas.itemconfig(pointer_outer, state="normal")
                    canvas.itemconfig(pointer_inner, state="normal")
                    canvas.itemconfig(pointer_tag, state="normal")

                    if len(trail_points) >= 2:
                        flat_coords = [coord for pt in trail_points for coord in pt]
                        canvas.coords(trail_line, *flat_coords)
                        canvas.itemconfig(trail_line, state="normal")

                    hide_at = time.monotonic() + self._idle_hide_seconds

                if ripple_state["active"]:
                    rx, ry, rr = ripple_state["x"], ripple_state["y"], ripple_state["r"]
                    canvas.coords(click_ripple, rx - rr, ry - rr, rx + rr, ry + rr)
                    ripple_state["r"] = rr + 5
                    if ripple_state["r"] > 42:
                        ripple_state["active"] = False
                        canvas.itemconfig(click_ripple, state="hidden")

                if hide_at is not None and time.monotonic() >= hide_at:
                    clear_pointer()
                    root.withdraw()
                    hide_at = None
                    self._active = False

                root.after(16, poll_commands)

            root.after(16, poll_commands)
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
