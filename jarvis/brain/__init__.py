"""Brain factory: build the configured brain (Claude default, Ollama fallback)."""
from __future__ import annotations

from ..config import Config
from .base import Brain, BrainError, Executor  # noqa: F401  (re-exported)


def get_brain(config: Config) -> Brain:
    """Construct the brain selected by config.brain.provider."""
    provider = config.brain.provider
    if provider == "claude":
        from .claude_brain import ClaudeBrain

        return ClaudeBrain(
            api_key=config.anthropic_api_key,
            model=config.brain.claude.model,
            max_tokens=config.brain.claude.max_tokens,
            temperature=config.brain.claude.temperature,
        )
    if provider == "ollama":
        from .ollama_brain import OllamaBrain

        return OllamaBrain(
            model=config.brain.ollama.model,
            host=config.ollama_host_env or config.brain.ollama.host,
            temperature=config.brain.ollama.temperature,
        )
    raise BrainError(f"Unknown brain provider: {provider!r} (expected claude|ollama).")
