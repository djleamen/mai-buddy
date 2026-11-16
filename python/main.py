"""Mai Buddy — pywebview spike entry point.

Boots a frameless, always-on-top native webview that loads the existing
renderer (``src/renderer/index.html``) and bridges JS calls into Python via
``api.Api``.

Run from the repo root:

    cd python
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python main.py
"""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

import webview
from dotenv import load_dotenv

# Ensure relative imports work whether launched as a module or a script.
PYTHON_DIR = Path(__file__).resolve().parent
REPO_ROOT = PYTHON_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from python.api import Api  # noqa: E402
from python.services.dock_service import install_dock_reopen  # noqa: E402
from python.services.hotkey_service import HotkeyService  # noqa: E402
from python.services.tray_service import TrayService  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("mai-buddy")


def main() -> None:
    load_dotenv(REPO_ROOT / ".env")

    index_path = REPO_ROOT / "src" / "renderer" / "index.html"
    if not index_path.exists():
        raise SystemExit(f"Renderer not found at {index_path}")

    api = Api()

    # The title bar marks its draggable parts with data-pywebview-drag-region,
    # but pywebview looks for the .pywebview-drag-region class unless told
    # otherwise. Direct targets only, so pressing a title-bar button never
    # starts a window drag.
    for key, value in (
        ("DRAG_REGION_SELECTOR", "[data-pywebview-drag-region]"),
        ("DRAG_REGION_DIRECT_TARGET_ONLY", True),
    ):
        if key in webview.settings:
            webview.settings[key] = value

    window = webview.create_window(
        title="Mai Buddy",
        url=str(index_path),
        js_api=api,
        width=400,
        height=600,
        frameless=True,
        easy_drag=False,  # drag by the title bar only (see settings above)
        on_top=True,
        transparent=True,
        resizable=True,
    )
    # Underscore-private: pywebview exposes public js_api attributes to page JS.
    api._window = window  # pylint: disable=protected-access

    def _quit():
        # Same rationale as Api.do_quit_app: hard-exit avoids cross-thread
        # Cocoa teardown deadlocks. History is already persisted per turn.
        import os
        log.info("quit requested via tray")
        threading.Timer(0.15, lambda: os._exit(0)).start()

    icon_path = REPO_ROOT / "assets" / "icon.png"
    # Show/hide/toggle all go through Api so one place tracks visibility.
    tray = TrayService(icon_path, on_show=api.do_show_window, on_hide=api.do_hide_window,
                       on_toggle=api.do_toggle_window, on_quit=_quit)
    tray.start()

    hotkey = HotkeyService(on_toggle=api.do_toggle_window)
    hotkey.start("Cmd+Shift+M")

    install_dock_reopen(api.do_show_window)

    debug = "--debug" in sys.argv or "MAI_DEBUG" in __import__("os").environ
    log.info("Starting pywebview (debug=%s)", debug)
    try:
        # Without icon=, the Dock shows the generic Python launcher icon.
        webview.start(debug=debug, icon=str(icon_path))
    finally:
        tray.stop()
        hotkey.stop()


if __name__ == "__main__":
    main()
