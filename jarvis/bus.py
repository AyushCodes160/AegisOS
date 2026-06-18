"""The command bus: the single pipeline every input feeds into.

    text (typed / push-to-talk / wake word)
        -> presenter shows "thinking"
        -> brain picks + runs skills (presenter shows "executing", logs each)
        -> presenter speaks the reply
        -> idle

Because typed input and (later) voice both call `CommandBus.handle()`, testing
the typed path tests the whole machine. A *presenter* renders progress; the
console uses ConsolePresenter, the overlay uses the HUD — same interface.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol

from .brain import BrainError, get_brain
from .brain.base import Brain
from .config import Config
from .platform import get_platform
from .skills.base import SkillContext, SkillRegistry, SkillResult

log = logging.getLogger(__name__)


class Presenter(Protocol):
    """How the bus reports progress. The HUD overlay and ConsolePresenter both
    satisfy this (it's the JarvisOverlay method set)."""

    def set_state(self, state: str) -> None: ...
    def say(self, text: str, caret: bool = True) -> None: ...
    def log_user(self, text: str) -> None: ...
    def log_sys(self, text: str, tag: str = "sys") -> None: ...
    def log_action(self, text: str, kind: str = "act", tag: str | None = None) -> None: ...
    def log_done(self, text: str, tag: str = "done") -> None: ...


class ConsolePresenter:
    """Prints pipeline progress to the terminal. Default for `jarvis text`."""

    def set_state(self, state: str) -> None:
        log.debug("state -> %s", state)

    def say(self, text: str, caret: bool = True) -> None:
        if text:
            print(f"🗣  {text}")

    def log_user(self, text: str) -> None:
        print(f"🧑 {text}")

    def log_sys(self, text: str, tag: str = "sys") -> None:
        print(f"   · {text}")

    def log_action(self, text: str, kind: str = "act", tag: str | None = None) -> None:
        mark = "✓" if kind == "ok" else "→"
        print(f"   {mark} {text}")

    def log_done(self, text: str, tag: str = "done") -> None:
        pass  # the spoken reply (say) already covers this on the console


@dataclass
class Response:
    reply: str
    ok: bool = True


class CommandBus:
    def __init__(
        self,
        config: Config,
        registry: SkillRegistry,
        brain: Brain,
        platform: Any,
        presenter: Presenter,
    ) -> None:
        self._config = config
        self._registry = registry
        self._brain = brain
        self._ctx = SkillContext(config=config, platform=platform)
        self._presenter = presenter

    def handle(self, text: str) -> Response:
        """Run one command through the full pipeline."""
        text = (text or "").strip()
        if not text:
            return Response(reply="", ok=True)

        p = self._presenter
        p.log_user(text)
        p.set_state("thinking")
        p.say("Working it out…")

        try:
            reply = self._brain.run(text, self._registry.tool_schemas(), self._execute)
        except BrainError as exc:
            p.set_state("idle")
            p.say(str(exc), caret=False)
            return Response(reply=str(exc), ok=False)

        p.set_state("speaking")
        p.say(reply, caret=False)
        p.log_done(reply)
        p.set_state("idle")
        return Response(reply=reply, ok=True)

    def _execute(self, name: str, args: dict[str, Any]) -> SkillResult:
        """Run one skill and reflect it on the presenter. Passed to the brain."""
        skill = self._registry.get(name)
        if skill is None:
            msg = f"I don't have a skill called '{name}'."
            self._presenter.log_action(msg, kind="sys", tag="skip")
            return SkillResult.failure(msg)

        self._presenter.set_state("executing")
        try:
            result = skill.execute(args, self._ctx)
        except Exception as exc:  # a skill bug must not crash the assistant
            log.exception("skill %s crashed", name)
            result = SkillResult.failure(f"The '{name}' skill hit an error: {exc}")

        self._presenter.log_action(
            result.summary, kind="ok" if result.ok else "act", tag=name
        )
        return result


def build_bus(config: Config, presenter: Presenter | None = None) -> CommandBus:
    """Wire up a ready-to-use command bus from config."""
    registry = SkillRegistry.discover()
    brain = get_brain(config)
    platform = get_platform()
    return CommandBus(
        config=config,
        registry=registry,
        brain=brain,
        platform=platform,
        presenter=presenter or ConsolePresenter(),
    )
