"""Open a Discord server/channel in Chrome — the headline web-automation example.

Approach (boring + reliable, per the brief): resolve the server/channel names to
their IDs from config, build Discord's deep link, and open it in the user's
already-logged-in Chrome. The deep link (discord.com/channels/<guild>/<channel>)
drops you straight into that exact channel — no clicking, no fragile DOM
scripting, and it survives the assistant process exiting.

A Playwright-based variant is provided for callers that need to *drive* Discord
(type a message, etc.); it's opt-in via config because controlling a logged-in
profile is finicky (Chrome must not already be using that profile).
"""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)

_DISCORD_CHANNEL_URL = "https://discord.com/channels/{guild}/{channel}"


def resolve_channel_url(config: Any, server: str, channel: str) -> tuple[str | None, str]:
    """Return (url, message). url is None with an explanatory message if the
    server/channel isn't configured. Pure logic — unit-testable."""
    discord_cfg = (config.web or {}).get("discord", {}) if hasattr(config, "web") else {}
    servers = discord_cfg.get("servers", {}) or {}

    server_key = _match_key(servers, server)
    if server_key is None:
        known = ", ".join(servers) or "(none configured)"
        return None, (
            f"I don't know a Discord server called '{server}'. Configured: {known}. "
            "Add it under web.discord.servers in config.yaml (with its IDs)."
        )
    server_entry = servers[server_key]
    guild_id = str(server_entry.get("guild_id", "")).strip()
    channels = server_entry.get("channels", {}) or {}

    channel_key = _match_key(channels, channel)
    if channel_key is None:
        known = ", ".join(channels) or "(none configured)"
        return None, (
            f"I don't know a channel called '{channel}' in '{server_key}'. "
            f"Configured: {known}. Add it under web.discord.servers."
            f"{server_key}.channels in config.yaml."
        )
    channel_id = str(channels[channel_key]).strip()

    if not guild_id.isdigit() or not channel_id.isdigit():
        return None, (
            f"The IDs for {server_key}/{channel_key} look unset. In Discord enable "
            "Developer Mode, right-click the server/channel, Copy ID, and paste "
            "them into config.yaml."
        )
    return _DISCORD_CHANNEL_URL.format(guild=guild_id, channel=channel_id), "ok"


def _match_key(mapping: dict, wanted: str) -> str | None:
    """Case-insensitive, whitespace-tolerant key lookup."""
    if not wanted:
        return None
    w = wanted.strip().lower()
    for key in mapping:
        if key.lower() == w:
            return key
    # Looser contains-match so "general" matches "general-chat", etc.
    for key in mapping:
        if w in key.lower() or key.lower() in w:
            return key
    return None


def open_with_playwright(config: Any, url: str) -> tuple[bool, str]:
    """Advanced/optional: open the channel using Playwright + a persistent Chrome
    profile (so you stay logged in). Used only when web.use_playwright is true.

    Note: the profile dir must not be in use by another Chrome instance. We use a
    dedicated Jarvis profile (config.web.chrome_user_data_dir) — log into Discord
    there once on first run."""
    from .. import paths

    web_cfg = config.web or {}
    user_data_dir = web_cfg.get("chrome_user_data_dir") or str(
        paths.MODELS_DIR / "chrome-profile"
    )
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False, (
            "Playwright isn't installed. pip install playwright && python -m "
            "playwright install chromium — or set web.use_playwright: false."
        )
    try:
        # We intentionally do NOT use the `with` form, which would tear the
        # browser down immediately; the assistant keeps it open.
        pw = sync_playwright().start()
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir, channel="chrome", headless=False
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url, wait_until="domcontentloaded")
        return True, "Opened the channel in Chrome (Playwright)."
    except Exception as exc:
        return False, (
            f"Playwright couldn't open Chrome ({exc}). If Chrome is already using "
            "that profile, close it, or set web.use_playwright: false to use the "
            "simple deep-link method."
        )
