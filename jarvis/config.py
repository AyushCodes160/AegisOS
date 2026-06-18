"""Load and validate Jarvis configuration.

Sources, in order:
  1. .env            -> environment variables (secrets, e.g. ANTHROPIC_API_KEY)
  2. config.yaml     -> structured config (falls back to config.example.yaml)

The result is a set of frozen dataclasses so the rest of the app gets typed,
attribute-style access (`cfg.brain.claude.model`) instead of dict-key soup,
and a clear `ConfigError` if something is missing or malformed.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from . import paths


class ConfigError(Exception):
    """Raised when configuration is missing or invalid. Message is user-facing."""


# --------------------------------------------------------------------------- #
# Typed config structures
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ClaudeConfig:
    model: str = "claude-sonnet-4-6"
    max_tokens: int = 1024
    temperature: float = 0.0


@dataclass(frozen=True)
class OllamaConfig:
    model: str = "qwen2.5:3b"
    host: str = "http://localhost:11434"
    temperature: float = 0.0


@dataclass(frozen=True)
class BrainConfig:
    provider: str = "claude"  # "claude" | "ollama"
    claude: ClaudeConfig = field(default_factory=ClaudeConfig)
    ollama: OllamaConfig = field(default_factory=OllamaConfig)


@dataclass(frozen=True)
class WakeWordConfig:
    enabled: bool = True
    model: str = "hey_jarvis"
    threshold: float = 0.5


@dataclass(frozen=True)
class STTConfig:
    model: str = "base"
    device: str = "auto"        # auto | cuda | cpu
    compute_type: str = "auto"  # auto | int8 | float16


@dataclass(frozen=True)
class TTSConfig:
    engine: str = "piper"       # piper | os
    piper_voice: str = "en_US-lessac-medium"
    speed: float = 1.0


@dataclass(frozen=True)
class AudioConfig:
    input_device: Any = None    # None | int index | str name
    sample_rate: int = 16000


@dataclass(frozen=True)
class VoiceConfig:
    wake_word: WakeWordConfig = field(default_factory=WakeWordConfig)
    stt: STTConfig = field(default_factory=STTConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)


@dataclass(frozen=True)
class Config:
    """Top-level config. `apps` and `web` stay as plain dicts on purpose: they
    are open-ended, user-extended maps, not fixed schemas."""
    brain: BrainConfig
    voice: VoiceConfig
    apps: dict[str, Any]
    web: dict[str, Any]
    log_level: str
    # Secrets pulled from the environment (never serialized back out).
    anthropic_api_key: str | None = None
    ollama_host_env: str | None = None
    # Where the config actually came from, for diagnostics.
    source_path: Path | None = None
    used_example: bool = False


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _get(d: dict, key: str, default: Any) -> Any:
    """dict.get that treats an explicit YAML null as 'use the default'."""
    val = d.get(key, default)
    return default if val is None else val


def _resolve_config_path(override: Path | None = None) -> tuple[Path, bool]:
    """Return (path, used_example). Prefer config.yaml; fall back to the example
    so a fresh clone still starts (with a warning surfaced by `doctor`)."""
    if override is not None:
        if not override.exists():
            raise ConfigError(f"Config file not found: {override}")
        return override, False
    if paths.CONFIG_FILE.exists():
        return paths.CONFIG_FILE, False
    if paths.CONFIG_EXAMPLE_FILE.exists():
        return paths.CONFIG_EXAMPLE_FILE, True
    raise ConfigError(
        "No config found. Expected config.yaml (or config.example.yaml) at:\n"
        f"  {paths.CONFIG_FILE}\n"
        "Fix: copy the example ->  cp config.example.yaml config.yaml"
    )


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def load_config(config_path: Path | None = None) -> Config:
    """Load .env + config.yaml into a typed Config. Raises ConfigError on bad
    YAML or a structurally invalid file; missing optional values use defaults.

    `config_path` overrides the default search (used by tests)."""
    # 1) Secrets from .env (does nothing if the file is absent).
    if paths.ENV_FILE.exists():
        load_dotenv(paths.ENV_FILE)

    # 2) Structured config.
    cfg_path, used_example = _resolve_config_path(config_path)
    try:
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Could not parse {cfg_path.name}:\n  {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{cfg_path.name} must be a YAML mapping at the top level.")

    brain_raw = _get(raw, "brain", {})
    claude_raw = _get(brain_raw, "claude", {})
    ollama_raw = _get(brain_raw, "ollama", {})
    voice_raw = _get(raw, "voice", {})
    ww_raw = _get(voice_raw, "wake_word", {})
    stt_raw = _get(voice_raw, "stt", {})
    tts_raw = _get(voice_raw, "tts", {})
    audio_raw = _get(voice_raw, "audio", {})

    config = Config(
        brain=BrainConfig(
            provider=_get(brain_raw, "provider", "claude"),
            claude=ClaudeConfig(
                model=_get(claude_raw, "model", "claude-sonnet-4-6"),
                max_tokens=int(_get(claude_raw, "max_tokens", 1024)),
                temperature=float(_get(claude_raw, "temperature", 0.0)),
            ),
            ollama=OllamaConfig(
                model=_get(ollama_raw, "model", "qwen2.5:3b"),
                host=_get(ollama_raw, "host", "http://localhost:11434"),
                temperature=float(_get(ollama_raw, "temperature", 0.0)),
            ),
        ),
        voice=VoiceConfig(
            wake_word=WakeWordConfig(
                enabled=bool(_get(ww_raw, "enabled", True)),
                model=_get(ww_raw, "model", "hey_jarvis"),
                threshold=float(_get(ww_raw, "threshold", 0.5)),
            ),
            stt=STTConfig(
                model=_get(stt_raw, "model", "base"),
                device=_get(stt_raw, "device", "auto"),
                compute_type=_get(stt_raw, "compute_type", "auto"),
            ),
            tts=TTSConfig(
                engine=_get(tts_raw, "engine", "piper"),
                piper_voice=_get(tts_raw, "piper_voice", "en_US-lessac-medium"),
                speed=float(_get(tts_raw, "speed", 1.0)),
            ),
            audio=AudioConfig(
                input_device=audio_raw.get("input_device"),
                sample_rate=int(_get(audio_raw, "sample_rate", 16000)),
            ),
        ),
        apps=_get(raw, "apps", {}),
        web=_get(raw, "web", {}),
        log_level=str(_get(_get(raw, "logging", {}), "level", "INFO")).upper(),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
        ollama_host_env=os.environ.get("OLLAMA_HOST") or None,
        source_path=cfg_path,
        used_example=used_example,
    )

    _validate(config)
    return config


def _validate(cfg: Config) -> None:
    """Cheap structural checks that fail fast with an actionable message."""
    if cfg.brain.provider not in ("claude", "ollama"):
        raise ConfigError(
            f'brain.provider must be "claude" or "ollama", got "{cfg.brain.provider}".'
        )
    if cfg.voice.stt.device not in ("auto", "cuda", "cpu"):
        raise ConfigError(
            f'voice.stt.device must be auto|cuda|cpu, got "{cfg.voice.stt.device}".'
        )
    if cfg.voice.tts.engine not in ("piper", "os"):
        raise ConfigError(
            f'voice.tts.engine must be piper|os, got "{cfg.voice.tts.engine}".'
        )
    if not isinstance(cfg.apps, dict):
        raise ConfigError("`apps` must be a mapping of alias -> launch target.")
