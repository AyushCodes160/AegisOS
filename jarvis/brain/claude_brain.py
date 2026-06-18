"""Claude (Anthropic API) brain — the default. Real tool-calling agentic loop.

This is what makes Jarvis *not* hardcoded: the user's words go to Claude, Claude
chooses which skill(s) to call from their schemas, we execute them, feed the
results back, and Claude phrases the final reply.
"""
from __future__ import annotations

import logging
from typing import Any

from .base import MAX_ITERATIONS, SYSTEM_PROMPT, BrainError, Executor

log = logging.getLogger(__name__)

# Models that reject sampling params (temperature/top_p) — sending them 400s.
# (Opus 4.7/4.8 and Fable 5 removed them; Sonnet/Haiku still accept them.)
_NO_SAMPLING_PREFIXES = ("claude-opus-4-7", "claude-opus-4-8", "claude-fable")


class ClaudeBrain:
    name = "claude"

    def __init__(
        self,
        api_key: str | None,
        model: str,
        max_tokens: int = 1024,
        temperature: float = 0.0,
    ) -> None:
        if not api_key:
            raise BrainError(
                "No ANTHROPIC_API_KEY set. Add it to .env, or switch "
                "brain.provider to 'ollama' in config.yaml."
            )
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise BrainError(
                "The 'anthropic' package isn't installed. Run: pip install anthropic"
            ) from exc

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model
        self._max_tokens = max_tokens
        self._temperature = temperature

    def _supports_sampling(self) -> bool:
        return not self._model.startswith(_NO_SAMPLING_PREFIXES)

    def _create(self, tools: list[dict[str, Any]], messages: list[dict[str, Any]]):
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "system": SYSTEM_PROMPT,
            "tools": tools,
            "messages": messages,
        }
        if self._supports_sampling():
            kwargs["temperature"] = self._temperature
        try:
            return self._client.messages.create(**kwargs)
        except self._anthropic.AuthenticationError as exc:
            raise BrainError(
                "Anthropic rejected the API key (401). Check ANTHROPIC_API_KEY in .env."
            ) from exc
        except self._anthropic.NotFoundError as exc:
            raise BrainError(
                f"Model '{self._model}' was not found (404). Fix brain.claude.model "
                "in config.yaml (e.g. claude-sonnet-4-6)."
            ) from exc
        except self._anthropic.APIConnectionError as exc:
            raise BrainError(
                "Couldn't reach the Anthropic API. Check your internet connection."
            ) from exc
        except self._anthropic.APIStatusError as exc:
            raise BrainError(f"Anthropic API error ({exc.status_code}): {exc.message}") from exc

    def run(self, user_text: str, tools: list[dict[str, Any]], execute: Executor) -> str:
        messages: list[dict[str, Any]] = [{"role": "user", "content": user_text}]

        for _ in range(MAX_ITERATIONS):
            response = self._create(tools, messages)

            if response.stop_reason != "tool_use":
                return self._final_text(response)

            # Record Claude's turn (text + tool_use blocks) verbatim.
            messages.append({"role": "assistant", "content": response.content})

            # Execute every tool Claude asked for, collect results.
            tool_results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                args = block.input if isinstance(block.input, dict) else {}
                log.info("skill call: %s(%s)", block.name, args)
                result = execute(block.name, args)
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result.summary,
                        "is_error": not result.ok,
                    }
                )
            messages.append({"role": "user", "content": tool_results})

        return "Sorry — that needed too many steps, so I stopped."

    @staticmethod
    def _final_text(response) -> str:
        parts = [b.text for b in response.content if getattr(b, "type", None) == "text"]
        text = " ".join(p.strip() for p in parts if p.strip())
        return text or "Done."
