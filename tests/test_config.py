"""Tests for config loading + validation."""
from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.config import ConfigError, load_config


def _write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "config.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_loads_example_config():
    """The committed example must parse and validate as-is."""
    example = Path(__file__).resolve().parent.parent / "config.example.yaml"
    cfg = load_config(example)
    assert cfg.brain.provider == "claude"
    assert cfg.brain.claude.model.startswith("claude-")
    assert "discord" in cfg.apps


def test_defaults_fill_missing_sections(tmp_path):
    """A near-empty config still produces a valid, fully-defaulted Config."""
    path = _write(tmp_path, "brain:\n  provider: claude\n")
    cfg = load_config(path)
    assert cfg.brain.claude.max_tokens == 1024
    assert cfg.voice.stt.model == "base"
    assert cfg.voice.stt.device == "auto"
    assert cfg.log_level == "INFO"


def test_invalid_provider_rejected(tmp_path):
    path = _write(tmp_path, "brain:\n  provider: gpt4\n")
    with pytest.raises(ConfigError, match="brain.provider"):
        load_config(path)


def test_invalid_stt_device_rejected(tmp_path):
    path = _write(tmp_path, "voice:\n  stt:\n    device: tpu\n")
    with pytest.raises(ConfigError, match="device"):
        load_config(path)


def test_malformed_yaml_raises_configerror(tmp_path):
    path = _write(tmp_path, "brain: [unclosed\n")
    with pytest.raises(ConfigError):
        load_config(path)


def test_missing_file_raises(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml")


def test_null_values_use_defaults(tmp_path):
    """Explicit YAML nulls should behave like 'unset', not crash."""
    path = _write(tmp_path, "brain:\n  claude:\n    model: null\n")
    cfg = load_config(path)
    assert cfg.brain.claude.model == "claude-sonnet-4-6"
