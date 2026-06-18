"""Tests for the Discord-channel URL resolution (Phase 6 web automation)."""
from __future__ import annotations

from types import SimpleNamespace

from jarvis.web.discord import resolve_channel_url


def _cfg(servers):
    return SimpleNamespace(web={"discord": {"servers": servers}})


_GOOD = {
    "myserver": {
        "guild_id": "111111111111111111",
        "channels": {"general": "222222222222222222"},
    }
}


def test_resolves_known_server_and_channel():
    url, msg = resolve_channel_url(_cfg(_GOOD), "myserver", "general")
    assert msg == "ok"
    assert url == "https://discord.com/channels/111111111111111111/222222222222222222"


def test_case_insensitive_and_loose_channel_match():
    url, _ = resolve_channel_url(_cfg(_GOOD), "MyServer", "General")
    assert url and url.endswith("222222222222222222")


def test_unknown_server_explains_fix():
    url, msg = resolve_channel_url(_cfg(_GOOD), "nope", "general")
    assert url is None
    assert "don't know a Discord server" in msg
    assert "config.yaml" in msg


def test_unknown_channel_explains_fix():
    url, msg = resolve_channel_url(_cfg(_GOOD), "myserver", "random")
    assert url is None
    assert "channel called 'random'" in msg


def test_unset_ids_are_caught():
    cfg = _cfg({"myserver": {"guild_id": "000", "channels": {"general": "abc"}}})
    url, msg = resolve_channel_url(cfg, "myserver", "general")
    assert url is None
    assert "Developer Mode" in msg
