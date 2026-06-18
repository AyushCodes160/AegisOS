"""Skill: open a specific Discord channel in Chrome (the brief's example)."""
from __future__ import annotations

from typing import Any

from ...web import discord
from ..base import Skill, SkillContext, SkillResult


class OpenDiscordChannelSkill(Skill):
    name = "open_discord_channel"
    description = (
        "Open a specific channel in a specific Discord server in Chrome (the "
        "user's logged-in profile). Use for requests like 'open Discord in Chrome "
        "and go to the general channel in my server'. Server and channel are "
        "names the user configured (e.g. server 'myserver', channel 'general')."
    )
    parameters = {
        "type": "object",
        "properties": {
            "server": {
                "type": "string",
                "description": "The Discord server name as configured (e.g. 'myserver').",
            },
            "channel": {
                "type": "string",
                "description": "The channel name (e.g. 'general').",
            },
        },
        "required": ["server", "channel"],
    }

    def execute(self, args: dict[str, Any], ctx: SkillContext) -> SkillResult:
        server = str(args.get("server", "")).strip()
        channel = str(args.get("channel", "")).strip()
        if not server or not channel:
            return SkillResult.failure("I need both a server and a channel name.")

        url, message = discord.resolve_channel_url(ctx.config, server, channel)
        if url is None:
            return SkillResult.failure(message)  # message explains the config fix

        # Opt-in Playwright path; default to the reliable deep-link-in-Chrome.
        if (ctx.config.web or {}).get("use_playwright"):
            ok, msg = discord.open_with_playwright(ctx.config, url)
            return SkillResult(ok=ok, summary=msg)

        result = ctx.platform.open_url(url, ctx.config.apps)
        if result.ok:
            return SkillResult.success(f"Opened #{channel} in {server} in Chrome.")
        return SkillResult(ok=False, summary=result.message)
