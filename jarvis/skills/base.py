"""The skill plugin system — Jarvis's core abstraction.

A *skill* is one self-contained capability (open an app, read the time, set the
volume...). Each skill declares:

  * `name`         — the tool name the LLM sees
  * `description`  — when/why to use it (the LLM picks skills from this)
  * `parameters`   — a JSON Schema for its arguments (exposed as the tool schema)
  * `execute()`    — what actually runs

Adding a capability = dropping one file in `skills/builtin/` that subclasses
`Skill`. The registry auto-discovers it; the core loop never changes.
"""
from __future__ import annotations

import abc
import importlib
import logging
import pkgutil
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class SkillContext:
    """Everything a skill might need to do its job, passed to execute().

    Keeps skills decoupled from globals: they get config + the platform layer
    rather than importing them directly."""
    config: Any                 # jarvis.config.Config
    platform: Any               # jarvis.platform.base.Platform


@dataclass
class SkillResult:
    """Outcome of running a skill.

    `summary` is fed back to the LLM as the tool result (so it can phrase the
    final spoken reply) and shown on the HUD log. Set `ok=False` for failures —
    the LLM is told it was an error and can recover or apologize."""
    ok: bool
    summary: str
    data: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def success(cls, summary: str, **data: Any) -> "SkillResult":
        return cls(ok=True, summary=summary, data=data)

    @classmethod
    def failure(cls, summary: str, **data: Any) -> "SkillResult":
        return cls(ok=False, summary=summary, data=data)


class Skill(abc.ABC):
    """Base class for all skills. Subclass it, set the three class attributes,
    implement execute()."""

    #: tool name (snake_case, stable — the LLM references it)
    name: str = ""
    #: one or two sentences: what it does AND when to use it
    description: str = ""
    #: JSON Schema for the arguments (an object schema). Empty = no args.
    parameters: dict[str, Any] = {"type": "object", "properties": {}}

    def __init__(self) -> None:
        if not self.name:
            raise ValueError(f"{type(self).__name__} must set a `name`")
        if not self.description:
            raise ValueError(f"{self.name}: must set a `description`")

    @abc.abstractmethod
    def execute(self, args: dict[str, Any], ctx: SkillContext) -> SkillResult:
        """Run the skill. `args` is validated against `parameters` by the LLM
        side, but treat it defensively anyway."""

    def to_tool_schema(self) -> dict[str, Any]:
        """Render as an Anthropic tool definition."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.parameters,
        }


class SkillRegistry:
    """Holds the available skills and exposes them as LLM tools."""

    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> None:
        if skill.name in self._skills:
            log.warning("skill %r already registered; overwriting", skill.name)
        self._skills[skill.name] = skill

    def get(self, name: str) -> Skill | None:
        return self._skills.get(name)

    def names(self) -> list[str]:
        return sorted(self._skills)

    def tool_schemas(self) -> list[dict[str, Any]]:
        """All skills as Anthropic tool definitions (stable order for caching)."""
        return [self._skills[n].to_tool_schema() for n in self.names()]

    def __len__(self) -> int:
        return len(self._skills)

    @classmethod
    def discover(cls, package: str = "jarvis.skills.builtin") -> "SkillRegistry":
        """Import every module in `package` and register each Skill subclass it
        defines. This is what makes 'add a file = add a capability' work."""
        registry = cls()
        pkg = importlib.import_module(package)
        for mod_info in pkgutil.iter_modules(pkg.__path__):
            module = importlib.import_module(f"{package}.{mod_info.name}")
            for attr in vars(module).values():
                if (
                    isinstance(attr, type)
                    and issubclass(attr, Skill)
                    and attr is not Skill
                    and attr.__module__ == module.__name__
                ):
                    try:
                        registry.register(attr())
                    except Exception:
                        log.exception("failed to load skill from %s", mod_info.name)
        log.info("loaded %d skill(s): %s", len(registry), ", ".join(registry.names()))
        return registry
