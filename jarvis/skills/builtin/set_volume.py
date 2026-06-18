"""Skill: set the system output volume."""
from __future__ import annotations

from typing import Any

from ..base import Skill, SkillContext, SkillResult


class SetVolumeSkill(Skill):
    name = "set_volume"
    description = (
        "Set the system output (speaker) volume to a percentage from 0 to 100. "
        "Use for 'set volume to N%', 'turn it up/down to N', 'mute' (0), or "
        "'max volume' (100)."
    )
    parameters = {
        "type": "object",
        "properties": {
            "percent": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100,
                "description": "Target volume, 0 (muted) to 100 (max).",
            }
        },
        "required": ["percent"],
    }

    def execute(self, args: dict[str, Any], ctx: SkillContext) -> SkillResult:
        percent = args.get("percent")
        if percent is None:
            return SkillResult.failure("No volume level was provided.")
        result = ctx.platform.set_volume(percent)
        return SkillResult(ok=result.ok, summary=result.message)
