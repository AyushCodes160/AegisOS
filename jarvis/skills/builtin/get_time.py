"""Skill: tell the current time and/or date."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..base import Skill, SkillContext, SkillResult


class GetTimeSkill(Skill):
    name = "get_time"
    description = (
        "Get the current local time and date. Use when the user asks what time "
        "it is, what day/date it is, or anything about the current clock/calendar."
    )
    parameters = {
        "type": "object",
        "properties": {
            "what": {
                "type": "string",
                "enum": ["time", "date", "both"],
                "description": "Whether they asked for the time, the date, or both.",
            }
        },
    }

    def execute(self, args: dict[str, Any], ctx: SkillContext) -> SkillResult:
        what = args.get("what", "time")
        now = datetime.now()
        # Build strings without platform-specific strftime codes (%-I is Unix
        # only, %#I is Windows only) so this works on both machines.
        hour12 = now.hour % 12 or 12
        ampm = "AM" if now.hour < 12 else "PM"
        time_str = f"{hour12}:{now.minute:02d} {ampm}"
        date_str = now.strftime("%A, %B ") + f"{now.day}, {now.year}"
        if what == "date":
            return SkillResult.success(f"Today is {date_str}.")
        if what == "both":
            return SkillResult.success(f"It's {time_str} on {date_str}.")
        return SkillResult.success(f"It's {time_str}.")
