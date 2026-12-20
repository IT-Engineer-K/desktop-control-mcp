# desktop-control-mcp

A desktop GUI control MCP server for Windows.  
It provides screen capture, window management, and mouse/keyboard input tools for MCP-compatible agents (such as Antigravity).

- [日本語 README](./README.md)
- [Security Policy (SECURITY.md, Japanese)](./SECURITY.md)

## Tools (11 total)

- **Screen & Window Inspection**
  - `take_screenshot`: Captures the primary display screenshot and actual screen resolution (with DPI scaling support).
  - `list_windows`: Lists visible top-level windows with titles, coordinates, and active status.
  - `focus_window`: Brings the first visible window matching the specified title substring to the foreground.
- **Mouse & Keyboard Control**
  - `mouse_move` / `mouse_click` / `mouse_drag` / `mouse_scroll` (supports smooth Bezier curved motion with easing, automatic coordinate scaling via `coord_space="screenshot"` for resized screenshots, and corner margin clamping to avoid unintended PyAutoGUI FailSafe triggers).
  - `type_text`: Supports text input including Japanese/Unicode (pastes via clipboard with `Ctrl+V` to prevent Japanese IME mangling, then restores the previous clipboard text).
  - `press_hotkey`: Presses key combinations (blocks `Ctrl+Alt+Delete` and `Win+L`).
- **Status & Safety Control**
  - `get_status`: Returns screen dimensions, cursor coordinates, emergency stop state, overlay status, and audit log path.
  - `resume_control`: Clears the lock triggered by the `ESC` emergency stop.

## Safety Features

- **ESC Emergency Stop**: A background watcher (~20ms polling interval) detects `ESC` key presses, aborts in-progress steps, and locks control tools (`focus_window`, mouse, and keyboard) until `resume_control()` is called.
- **Visual Indicator**: While control tools are executing, displays a click-through border around the primary display, a top-right status badge (`● AI操作中 ... [ESC停止]`), a blue pointer halo (`AI`), movement trail, and click ripples, then automatically hides them once finished. It does not modify the OS system cursor, so the original cursor remains unaffected even on abnormal termination.
- **Audit Logging**: Records executed operations to `~/.desktop-control-mcp/audit.jsonl`. To avoid persisting sensitive input, `type_text` logs only the character count and whether Enter was pressed rather than the text itself.

## Requirements

- Windows 10 / 11
- Python 3.10+

## Installation

```powershell
git clone https://github.com/IT-Engineer-K/desktop-control-mcp.git
cd desktop-control-mcp
pip install -e .
```

## MCP Client Configuration Example

Add the following entry to `mcp_config.json`:

```json
{
  "mcpServers": {
    "desktop-control-mcp": {
      "command": "python",
      "args": [
        "-m",
        "desktop_control_mcp.server"
      ]
    }
  }
}
```

### Environment Variables (Optional)

- `DESKTOP_CONTROL_OVERLAY`: Set to `0` to disable the visual overlay (default: `1`).
- `DESKTOP_CONTROL_LOG_PATH`: Override the audit log output path (default: `~/.desktop-control-mcp/audit.jsonl`).

## Usage Notes

- This tool directly controls the mouse and keyboard on your local PC.
- To prevent unintended clicks or deletions, monitor the screen during critical operations and press `ESC` immediately if anything looks wrong.
- When automating interactions with external services whose terms restrict automation, follow each service's terms of service.
- See [SECURITY.md](./SECURITY.md) (in Japanese) for detailed security policies.

## License

MIT License ([LICENSE](./LICENSE))
