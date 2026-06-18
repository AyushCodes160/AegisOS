"""The platform interface every OS implementation must satisfy.

The rest of the app talks to a `Platform` and never branches on OS itself.
macos.py and windows.py provide identical interfaces; `get_platform()` in
__init__.py returns the right one. App names/paths come from the per-OS alias
map in config — so fixing a wrong name is a config edit, not a code change.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Any


@dataclass
class ActionResult:
    """Result of a platform action. `message` is human/LLM-facing."""
    ok: bool
    message: str


class Platform(abc.ABC):
    """Operating-system actions. One concrete subclass per OS."""

    name: str = "base"

    @abc.abstractmethod
    def open_app(self, alias: str, apps_config: dict[str, Any]) -> ActionResult:
        """Launch an app by its config alias (e.g. "discord"). Resolves the
        per-OS launch target from `apps_config` and starts it."""

    @abc.abstractmethod
    def set_volume(self, percent: int) -> ActionResult:
        """Set the system output volume to 0-100%."""

    @abc.abstractmethod
    def open_url(self, url: str, apps_config: dict[str, Any]) -> ActionResult:
        """Open a URL in Chrome (the user's logged-in profile) when possible,
        falling back to the default browser."""

    # -- shared helpers ---------------------------------------------------- #
    @staticmethod
    def _clamp_percent(percent: int) -> int:
        try:
            return max(0, min(100, int(percent)))
        except (TypeError, ValueError):
            return 50
