"""Clicking the Dock icon brings the window back (macOS only).

Once the window is hidden there is nothing left on screen to click, and the
menu-bar item can sit behind the notch when the menu bar is full, so the Dock
icon has to work as a way back. AppKit reports a Dock click to the application
delegate as a "reopen". pywebview owns that delegate and does not handle it,
so the handler is added to pywebview's delegate class.
"""

from __future__ import annotations

import logging
import sys
from typing import Callable

log = logging.getLogger("mai-buddy.dock")


def install_dock_reopen(on_reopen: Callable[[], object]) -> bool:
    """Call ``on_reopen`` whenever the Dock icon is clicked. Must run before
    ``webview.start()``. Returns False where it can't be installed."""
    if sys.platform != "darwin":
        return False
    try:
        import objc  # type: ignore
        from webview.platforms.cocoa import BrowserView  # type: ignore
    except Exception:  # pylint: disable=broad-except
        log.warning("Dock reopen unavailable (pywebview cocoa backend not importable)")
        return False

    def handle_reopen(_self, _app, _has_visible_windows):
        try:
            on_reopen()
        except Exception:  # pylint: disable=broad-except
            log.exception("dock reopen failed")
        return False  # handled here; skip AppKit's default reopen behaviour

    try:
        objc.classAddMethods(
            BrowserView.AppDelegate,
            [
                objc.selector(
                    handle_reopen,
                    selector=b"applicationShouldHandleReopen:hasVisibleWindows:",
                    signature=b"Z@:@Z",
                )
            ],
        )
    except Exception:  # pylint: disable=broad-except
        log.exception("could not install Dock reopen handler")
        return False
    return True
