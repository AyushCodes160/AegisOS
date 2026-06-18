"""Tests for the skill plugin system and the built-in skills."""
from __future__ import annotations

from jarvis.skills.base import Skill, SkillContext, SkillRegistry, SkillResult


def test_discovery_loads_builtins():
    reg = SkillRegistry.discover()
    names = set(reg.names())
    assert {"get_time", "open_app", "set_volume", "web_search"} <= names


def test_tool_schemas_shape():
    reg = SkillRegistry.discover()
    schemas = reg.tool_schemas()
    assert schemas, "expected tool schemas"
    for s in schemas:
        assert set(s) == {"name", "description", "input_schema"}
        assert s["input_schema"]["type"] == "object"
    # Stable (sorted) order keeps the prompt cache-friendly.
    assert [s["name"] for s in schemas] == sorted(s["name"] for s in schemas)


def test_get_time_runs_without_platform():
    reg = SkillRegistry.discover()
    ctx = SkillContext(config=None, platform=None)
    result = reg.get("get_time").execute({"what": "time"}, ctx)
    assert result.ok
    assert ":" in result.summary  # contains a clock time


def test_skill_requires_name_and_description():
    class Bad(Skill):
        name = ""
        description = "x"

        def execute(self, args, ctx):  # pragma: no cover
            return SkillResult.success("ok")

    try:
        Bad()
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected ValueError for missing name")


def test_open_app_uses_platform_and_config():
    """open_app should delegate to the platform with the config alias map."""
    reg = SkillRegistry.discover()

    class FakePlatform:
        def __init__(self):
            self.calls = []

        def open_app(self, alias, apps_config):
            self.calls.append((alias, apps_config))
            from jarvis.platform.base import ActionResult

            return ActionResult(True, f"Opened {alias}.")

    class FakeConfig:
        apps = {"discord": {"macos": "Discord"}}

    platform = FakePlatform()
    ctx = SkillContext(config=FakeConfig(), platform=platform)
    result = reg.get("open_app").execute({"app": "Discord"}, ctx)
    assert result.ok
    assert platform.calls == [("discord", {"discord": {"macos": "Discord"}})]
