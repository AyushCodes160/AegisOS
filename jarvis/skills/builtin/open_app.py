"""Skill: open / launch a desktop application."""
from __future__ import annotations

from typing import Any

from ..base import Skill, SkillContext, SkillResult


class OpenAppSkill(Skill):
    name = "open_app"
    description = (
        "Open or launch a desktop application by name (e.g. Discord, Chrome, "
        "Minecraft, VS Code, Spotify). Use for any 'open X', 'launch X', or "
        "'start X' request. For multiple apps, call this once per app."
    )
    parameters = {
        "type": "object",
        "properties": {
            "app": {
                "type": "string",
                "description": (
                    "The app to open. Prefer a known alias from the config "
                    "(discord, chrome, minecraft, vscode, spotify); otherwise "
                    "pass the app's plain name."
                ),
            }
        },
        "required": ["app"],
    }

    def execute(self, args: dict[str, Any], ctx: SkillContext) -> SkillResult:
        app = str(args.get("app", "")).strip().lower()
        if not app:
            return SkillResult.failure("No app name was provided.")
        result = ctx.platform.open_app(app, ctx.config.apps)
        return SkillResult(ok=result.ok, summary=result.message, data={"app": app})
