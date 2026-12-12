# Copilot Instructions for Mai Buddy

## Project Overview
Mai Buddy is a personal desktop AI assistant powered by Anthropic Claude. It is a
Python app built on **pywebview**: a frameless, always-on-top window with a
menu-bar (tray) icon and a global hotkey. Claude can call a small set of local
tools (filesystem, shell, GitHub) through a tool-use loop.

The app used to be an Electron + OpenAI + ElevenLabs app. That code has been
removed; don't reintroduce Node/Electron dependencies, OpenAI, or voice features.

## Technology Stack
- **Runtime**: Python 3.10+
- **UI**: pywebview (WKWebView on macOS) rendering `src/renderer/index.html`
- **AI**: `anthropic` SDK (Messages API with tool use), default model in
  `python/services/ai_service.py` (`DEFAULT_MODEL`)
- **Desktop integration**: pystray (tray icon), pynput (global hotkey), PyObjC
  dock handling on macOS
- **Secrets**: `keyring` (macOS keychain); other settings in a JSON file in the
  per-user config directory
- **Renderer**: plain JS, Markdown via vendored `marked`, sanitized with vendored
  DOMPurify, strict Content-Security-Policy

## Architecture
- `python/main.py`: entry point; creates the pywebview window and starts the
  tray, hotkey and dock services.
- `python/api.py`: the JS-facing API. The renderer calls Electron-style
  `ipcRenderer.invoke(channel, ...args)`; `src/renderer/pywebview-bridge.js`
  forwards each call to `Api.invoke`, which dispatches to a `do_<channel>`
  method. Anything that is not a channel handler must be underscore-private,
  because pywebview exposes every public attribute to page JS.
- `python/services/ai_service.py`: Claude wrapper, persistent history, and the
  tool-use loop (`MAX_TOOL_ITERATIONS`, history windowing at safe boundaries).
- `python/services/mcp_tools.py`: built-in tools and their guards.
- `python/services/store.py`: settings + keychain secrets.
- `python/services/history_store.py`: conversation history (JSON, capped).
- `python/services/{tray,hotkey,dock}_service.py`: desktop integration.

## Security Rules (keep these intact)
- `execute_command` and `write_file` always require user approval
  (`TOOLS_REQUIRING_APPROVAL`); the approval prompt fails closed.
- Filesystem tools are confined to the home directory and refuse credential
  stores and the app's own config directory (`_assert_safe_path`).
- `_BLOCKED_COMMAND_PATTERNS` is defence in depth for destructive commands.
- Never send keychain secrets to the renderer; it only receives presence flags.
- Renderer HTML must be sanitized with DOMPurify; keep the CSP strict.

## Development Workflow
```bash
cd python
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py            # add --debug (or MAI_DEBUG=1) for devtools
```
Or from the repo root: `./setup.sh` then `./start.sh`.

## Testing
```bash
pip install pytest
pytest python/tests -q
```
The tests cover the pure-Python parts (tool guards, tool loop, settings,
renderer CSP). pywebview/pystray/pynput need a display and are exercised by
running the app.

## Common Tasks

### Adding a tool
1. Write a handler in `python/services/mcp_tools.py` and register it in
   `_build_registry()` with a JSON schema.
2. If it has side effects on the user's machine, add its name to
   `TOOLS_REQUIRING_APPROVAL` in `ai_service.py`.
3. Add tests under `python/tests/`.

### Adding a renderer → Python call
Add a `do_<snake_case_channel>` method to `Api` and call
`ipcRenderer.invoke('<kebab-case-channel>', ...)` from the renderer.

## External Resources
- [Anthropic API reference](https://docs.anthropic.com/en/api)
- [pywebview documentation](https://pywebview.flowrl.com/)
