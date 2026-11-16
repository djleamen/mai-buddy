"""JS-facing API exposed to the renderer through pywebview.

The renderer uses Electron-style ``ipcRenderer.invoke('channel', ...args)``
calls. ``pywebview-bridge.js`` forwards every call to ``Api.invoke`` here, which
dispatches to the matching handler. New channels can be added by defining a
``do_<snake_channel>`` method on this class.

pywebview exposes every public method to page JS and recurses into every
public attribute, so anything that is not a channel handler (the window, the
AI service) is underscore-private.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from .services import mcp_tools, store
from .services.ai_service import AIService

log = logging.getLogger("mai-buddy.api")


class Api:
    def __init__(self) -> None:
        self._window = None  # set by main() once the pywebview window exists
        self._visible = True
        self._ai = AIService()
        self._ai.approve_tool = self._approve_tool

    def _approve_tool(self, name: str, tool_input: Dict[str, Any]) -> bool:
        """Native yes/no dialog before the AI runs a side-effecting tool."""
        if self._window is None:
            return False
        if name == "execute_command":
            title = "Allow Mai Buddy to run this command?"
            detail = str(tool_input.get("command", ""))
        else:
            title = "Allow Mai Buddy to write this file?"
            content = str(tool_input.get("content") or "")
            preview = content[:400] + ("…" if len(content) > 400 else "")
            detail = f"{tool_input.get('path', '')}\n({len(content)} characters)\n\n{preview}"
        try:
            return bool(self._window.create_confirmation_dialog(title, detail))
        except Exception as exc:  # pylint: disable=broad-except
            log.warning("Could not show approval dialog: %s", exc)
            return False

    def _channel_to_method(self, channel: str) -> str:
        return "do_" + channel.replace("-", "_")

    def invoke(self, channel: str, args: List[Any] | None = None) -> Any:
        """Single dispatcher called from JS."""
        args = args or []
        method_name = self._channel_to_method(channel)
        handler = getattr(self, method_name, None)
        if handler is None:
            log.warning("Unhandled IPC channel: %s", channel)
            return {"success": False, "error": f"Unknown channel: {channel}"}
        try:
            return handler(*args)
        except Exception as exc:  # pragma: no cover
            log.exception("Handler %s failed", channel)
            return {"success": False, "error": str(exc)}

    def do_get_settings(self) -> Dict[str, Any]:
        # Never echo plaintext secrets to the renderer; the UI only needs the
        # non-secret settings plus `has<Key>` presence flags.
        return store.get_public_settings()

    def do_save_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        store.save_settings(settings or {})
        self._ai.reload()
        if self._window is not None:
            try:
                self._window.on_top = bool(settings.get("alwaysOnTop", True))
            except Exception:
                pass
        return {"success": True}

    def do_send_message(self, message: str) -> Dict[str, Any]:
        return self._ai.process_message(message or "")

    def do_clear_conversation(self) -> Dict[str, Any]:
        self._ai.clear_history()
        return {"success": True}

    def do_get_conversation_history(self) -> Dict[str, Any]:
        return {"success": True, "history": self._ai.get_history()}

    def do_mcp_get_connections(self) -> Dict[str, Any]:
        connections = mcp_tools.list_connections()
        return {
            "success": True,
            "connections": connections,
            "stats": {"total": len(connections), "connected": len(connections)},
        }

    def do_mcp_get_available_types(self) -> Dict[str, Any]:
        return {"success": True, "types": mcp_tools.list_available_types()}

    def do_mcp_get_connection_schema(self, type_or_id: str | None = None) -> Dict[str, Any]:
        return {"success": True, "schema": mcp_tools.get_connection_schema(type_or_id or "")}

    def do_mcp_save_connection_config(
        self, type_or_id: str | None = None, values: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return mcp_tools.save_connection_config(type_or_id or "", values or {})

    def do_mcp_add_connection(self, *_args: Any) -> Dict[str, Any]:
        return {"success": True}

    def do_mcp_remove_connection(self, *_args: Any) -> Dict[str, Any]:
        return {"success": True}

    def do_mcp_test_connection(self, connection_id: str | None = None) -> Dict[str, Any]:
        # Renderer expects {success, result: {success, message}}.
        try:
            inner = mcp_tools.test_connection(connection_id or "")
        except Exception as exc:
            log.exception("mcp test_connection failed")
            inner = {"success": False, "message": str(exc)}
        return {"success": True, "result": inner, "id": connection_id}

    def do_mcp_get_tools(self, connection_type: str | None = None) -> Dict[str, Any]:
        return {"success": True, "tools": mcp_tools.list_tools(connection_type)}

    def do_mcp_execute_tool(self, name: str, params: Dict[str, Any] | None = None) -> Dict[str, Any]:
        return mcp_tools.execute_tool(name, params or {})

    def do_mcp_reconnect_all(self) -> Dict[str, Any]:
        return {"success": True}

    def do_text_to_speech(self, *_args: Any) -> Dict[str, Any]:
        return {"success": False, "error": "Voice not implemented in spike"}

    def do_start_listening(self) -> Dict[str, Any]:
        return {"success": False, "error": "Voice not implemented in spike"}

    def do_stop_listening(self) -> Dict[str, Any]:
        return {"success": True}

    def do_get_available_voices(self) -> Dict[str, Any]:
        return {"success": True, "voices": []}

    def _window_visible(self) -> bool:
        """pywebview has no "is shown" accessor. Ask the native window when
        the platform exposes one (it also knows about hides we didn't cause,
        e.g. Cmd+H); otherwise fall back to our own bookkeeping."""
        is_visible = getattr(getattr(self._window, "native", None), "isVisible", None)
        if callable(is_visible):
            try:
                return bool(is_visible())
            except Exception:
                pass
        return self._visible

    def do_hide_window(self) -> Dict[str, Any]:
        if self._window is not None:
            try:
                self._window.hide()
                self._visible = False
            except Exception:
                log.exception("hide window failed")
        return {"success": True}

    def do_show_window(self) -> Dict[str, Any]:
        if self._window is not None:
            try:
                self._window.show()
                self._visible = True
            except Exception:
                log.exception("show window failed")
        return {"success": True}

    def do_toggle_window(self) -> Dict[str, Any]:
        if self._window is None:
            return {"success": False}
        if self._window_visible():
            return self.do_hide_window()
        return self.do_show_window()

    def do_show_settings(self) -> Dict[str, Any]:
        return {"success": True}

    def do_show_mcp_manager(self) -> Dict[str, Any]:
        return {"success": True}

    def do_quit_app(self) -> Dict[str, Any]:
        # Cocoa requires window.destroy() and NSStatusItem teardown on the main
        # thread, but we're being called from the JS bridge worker thread, so a
        # cooperative shutdown deadlocks the NSApp run loop. History is already
        # persisted after every turn, so a hard exit is safe and reliable.
        import os, threading
        log.info("quit requested; exiting process")
        threading.Timer(0.15, lambda: os._exit(0)).start()
        return {"success": True}
