"""Tests for the command bus, using a stub brain (no network / no Claude).

The stub drives the same `execute` callback the real brain uses, so this proves
the bus + skill registry + presenter wiring end-to-end without an API key.
"""
from __future__ import annotations

from jarvis.bus import CommandBus, Response
from jarvis.skills.base import SkillRegistry, SkillResult


class RecordingPresenter:
    def __init__(self):
        self.states: list[str] = []
        self.said: list[str] = []
        self.actions: list[str] = []

    def set_state(self, state): self.states.append(state)
    def say(self, text, caret=True): self.said.append(text)
    def log_user(self, text): pass
    def log_sys(self, text, tag="sys"): pass
    def log_action(self, text, kind="act", tag=None): self.actions.append(text)
    def log_done(self, text, tag="done"): pass


class StubBrain:
    """A brain that calls a fixed skill, then 'speaks' — no LLM involved."""
    name = "stub"

    def __init__(self, skill_name, skill_args, reply):
        self._skill_name = skill_name
        self._skill_args = skill_args
        self._reply = reply
        self.executed = None

    def run(self, user_text, tools, execute):
        self.executed = execute(self._skill_name, self._skill_args)
        return self._reply


def _bus(brain, presenter):
    return CommandBus(
        config=None,
        registry=SkillRegistry.discover(),
        brain=brain,
        platform=None,
        presenter=presenter,
    )


def test_bus_runs_skill_and_speaks_reply():
    brain = StubBrain("get_time", {"what": "time"}, "It's go time.")
    presenter = RecordingPresenter()
    resp = _bus(brain, presenter).handle("what time is it")

    assert isinstance(resp, Response) and resp.ok
    assert resp.reply == "It's go time."
    assert brain.executed.ok                      # the skill actually ran
    assert presenter.said[-1] == "It's go time."  # reply spoken
    assert presenter.states[-1] == "idle"         # returns to idle
    assert "executing" in presenter.states        # passed through executing


def test_bus_handles_unknown_skill_gracefully():
    brain = StubBrain("no_such_skill", {}, "hmm")
    presenter = RecordingPresenter()
    _bus(brain, presenter).handle("do a thing")
    assert brain.executed.ok is False
    assert "don't have a skill" in brain.executed.summary


def test_bus_surfaces_brain_errors():
    from jarvis.brain import BrainError

    class FailingBrain:
        name = "boom"
        def run(self, user_text, tools, execute):
            raise BrainError("no API key, add it to .env")

    presenter = RecordingPresenter()
    resp = _bus(FailingBrain(), presenter).handle("hello")
    assert resp.ok is False
    assert "no API key" in resp.reply
    assert presenter.states[-1] == "idle"


def test_empty_command_is_noop():
    presenter = RecordingPresenter()
    resp = _bus(StubBrain("get_time", {}, "x"), presenter).handle("   ")
    assert resp.reply == "" and resp.ok


def test_skill_crash_is_contained():
    """A crashing skill must not take down the bus."""
    reg = SkillRegistry.discover()

    from jarvis.skills.base import Skill

    class Boom(Skill):
        name = "boom"
        description = "always crashes (test skill)"

        def execute(self, args, ctx):
            raise RuntimeError("kaboom")

    reg.register(Boom())
    brain = StubBrain("boom", {}, "ok")
    presenter = RecordingPresenter()
    bus = CommandBus(config=None, registry=reg, brain=brain, platform=None, presenter=presenter)
    bus.handle("trigger boom")
    assert brain.executed.ok is False
    assert "error" in brain.executed.summary.lower()
