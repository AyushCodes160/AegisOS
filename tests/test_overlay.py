"""Tests for the HUD overlay bridge that don't require a display.

We exercise HTML resolution, state validation, and the JS-call encoding by
stubbing the pywebview window, so these run headless on any machine.
"""
from __future__ import annotations

import json

import pytest

from jarvis.ui.overlay import _HUD_PRIMARY, JarvisOverlay


class _FakeWindow:
    """Captures evaluate_js calls instead of touching a real browser."""

    def __init__(self):
        self.calls: list[str] = []

    def evaluate_js(self, js: str):
        self.calls.append(js)


def test_resolves_to_bundled_hud_by_default():
    o = JarvisOverlay()
    assert o._html_path == _HUD_PRIMARY


def test_explicit_missing_path_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        JarvisOverlay(tmp_path / "does-not-exist.html")


def test_explicit_path_is_used(tmp_path):
    hud = tmp_path / "my-hud.html"
    hud.write_text("<html></html>", encoding="utf-8")
    o = JarvisOverlay(hud)
    assert o._html_path == hud.resolve()


def test_bundled_hud_exposes_hooks_on_window():
    """The wiring step must have exposed the three hooks globally."""
    html = _HUD_PRIMARY.read_text(encoding="utf-8")
    assert "window.setState = setState" in html
    assert "window.setLive" in html
    assert "window.log" in html


def test_set_state_encodes_arg():
    o = JarvisOverlay()
    o._window = _FakeWindow()
    o.set_state("executing")
    assert o._window.calls == ['window.setState("executing")']


def test_say_includes_caret_flag():
    o = JarvisOverlay()
    o._window = _FakeWindow()
    o.say('he said "hi"\nbye')          # quotes + newline must be safe
    o.say("final line", caret=False)
    assert o._window.calls[0] == f"window.setLive({json.dumps('he said \"hi\"\nbye')}, true)"
    assert o._window.calls[1] == 'window.setLive("final line", false)'


def test_log_action_maps_to_kind_tag_text_order():
    o = JarvisOverlay()
    o._window = _FakeWindow()
    o.log_action("Launch Chrome", kind="act", tag="run")
    assert o._window.calls == ['window.log("act", "run", "Launch Chrome")']


def test_log_action_default_tag_per_kind():
    o = JarvisOverlay()
    o._window = _FakeWindow()
    o.log_action("done thing", kind="ok")
    assert o._window.calls == ['window.log("ok", "done", "done thing")']


def test_log_convenience_wrappers():
    o = JarvisOverlay()
    o._window = _FakeWindow()
    o.log_user("hi there")
    o.log_sys("parsed", tag="plan")
    o.log_done("complete")
    assert o._window.calls == [
        'window.log("you", "you", "hi there")',
        'window.log("sys", "plan", "parsed")',
        'window.log("ok", "done", "complete")',
    ]


def test_calls_before_start_are_noops(caplog):
    o = JarvisOverlay()           # no window yet
    o.set_state("idle")           # must not raise
    assert any("not started" in r.message for r in caplog.records)


def test_unknown_state_warns_but_still_calls(caplog):
    o = JarvisOverlay()
    o._window = _FakeWindow()
    o.set_state("dancing")
    assert o._window.calls == ['window.setState("dancing")']
    assert any("unknown state" in r.message for r in caplog.records)
