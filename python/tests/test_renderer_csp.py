"""The main window's CSP must leave the pywebview bridge working.

pywebview builds ``window.pywebview.api`` with ``new Function(...)`` and hands
Python return values back through ``eval(...)``. Without ``'unsafe-eval'`` in
``script-src`` both throw, ``pywebviewready`` never fires, and every
``ipcRenderer.invoke`` (quit, hide, settings, chat) queues forever.
"""
import re
from pathlib import Path

import pytest

RENDERER_DIR = Path(__file__).resolve().parents[2] / "src" / "renderer"
INDEX_HTML = RENDERER_DIR / "index.html"


def _script_src() -> list[str]:
    html = INDEX_HTML.read_text(encoding="utf-8")
    match = re.search(
        r'<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]*)"', html
    )
    assert match, "index.html has no Content-Security-Policy meta tag"
    for directive in match.group(1).split(";"):
        parts = directive.split()
        if parts and parts[0] == "script-src":
            return parts[1:]
    raise AssertionError("CSP has no script-src directive")


def test_csp_allows_the_eval_pywebview_needs_for_its_js_bridge():
    assert "'unsafe-eval'" in _script_src()


def test_csp_still_blocks_remote_scripts():
    remote = [s for s in _script_src() if not (s.startswith("'") and s.endswith("'"))]
    assert remote == [], f"script-src must not allow remote hosts: {remote}"


@pytest.mark.parametrize("filename", ["index.html", "renderer.js"])
def test_no_inline_event_handlers_because_the_csp_silently_drops_them(filename):
    # script-src without 'unsafe-inline' ignores onclick="..." attributes, so a
    # button wired that way does nothing. Use addEventListener / data-action.
    source = (RENDERER_DIR / filename).read_text(encoding="utf-8")
    inline = re.findall(r"""<[^<>]*\son[a-z]+\s*=\s*["']""", source)
    assert inline == [], f"{len(inline)} inline handler(s) in {filename}"
