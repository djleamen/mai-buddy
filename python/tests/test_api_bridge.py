"""What ``Api`` hands to pywebview's JS bridge, and its window show/hide logic.

pywebview exposes every public method of the ``js_api`` object to page
JavaScript and *recurses into every public attribute*, so a public
``api.window`` or ``api.ai`` puts the whole Window / AIService surface on
``window.pywebview.api``. Internal collaborators must stay underscore-private.

pywebview also has no "is the window shown" accessor, so ``Api`` has to work
that out itself for toggle (global hotkey, tray "Show / Hide") to be able to
bring a hidden window back.
"""
import sys
import types

import pytest

# CI installs only pytest, so stub the anthropic SDK before importing the api
# module (ai_service does ``from anthropic import Anthropic`` at module load).
if "anthropic" not in sys.modules:
    _stub = types.ModuleType("anthropic")
    _stub.Anthropic = type("Anthropic", (), {"__init__": lambda self, *a, **k: None})
    sys.modules["anthropic"] = _stub

from python import api as api_module  # noqa: E402


class _FakeAI:
    """Stands in for AIService so tests never touch the keyring or history."""

    approve_tool = None


class _FakeWindow:
    """Like pywebview's Window: show()/hide(), nothing that reports state."""

    def __init__(self):
        self.calls = []

    def show(self):
        self.calls.append("show")

    def hide(self):
        self.calls.append("hide")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(api_module, "AIService", _FakeAI)
    instance = api_module.Api()
    instance._window = _FakeWindow()
    return instance


def test_api_has_no_public_attributes_for_pywebview_to_recurse_into(api):
    assert [name for name in vars(api) if not name.startswith("_")] == []


def test_toggle_hides_a_visible_window(api):
    api.do_toggle_window()
    assert api._window.calls == ["hide"]


def test_toggle_shows_a_window_that_was_hidden(api):
    api.do_hide_window()
    api.do_toggle_window()
    assert api._window.calls == ["hide", "show"]


def test_toggle_trusts_the_native_window_over_its_own_bookkeeping(api):
    # e.g. Cmd+H hid the whole app without going through Api.
    api._window.native = types.SimpleNamespace(isVisible=lambda: False)
    api.do_toggle_window()
    assert api._window.calls == ["show"]
