"""Ollama brain — the optional OFFLINE fallback (behind the config toggle).

Cloud Claude is the default because the dev Mac only has 8GB RAM. This path is
fully wired but lightly tested; enable it with brain.provider: ollama and a
small tool-capable model (qwen2.5:3b / llama3.2:3b). It mirrors the same agentic
loop using Ollama's /api/chat tool-calling.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from .base import MAX_ITERATIONS, SYSTEM_PROMPT, BrainError, Executor

log = logging.getLogger(__name__)


class OllamaBrain:
    name = "ollama"

    def __init__(self, model: str, host: str, temperature: float = 0.0) -> None:
        try:
            import requests
        except ImportError as exc:  # pragma: no cover
            raise BrainError("The 'requests' package isn't installed.") from exc
        self._requests = requests
        self._model = model
        self._host = host.rstrip("/")
        self._temperature = temperature

    def _to_ollama_tools(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        # Anthropic tool schema -> Ollama/OpenAI function schema.
        return [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["input_schema"],
                },
            }
            for t in tools
        ]

    def _chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]):
        try:
            resp = self._requests.post(
                f"{self._host}/api/chat",
                json={
                    "model": self._model,
                    "messages": messages,
                    "tools": tools,
                    "stream": False,
                    "options": {"temperature": self._temperature},
                },
                timeout=60,
            )
            resp.raise_for_status()
            return resp.json()["message"]
        except self._requests.exceptions.ConnectionError as exc:
            raise BrainError(
                f"Couldn't reach Ollama at {self._host}. Start it with `ollama serve` "
                "or switch brain.provider back to 'claude'."
            ) from exc
        except Exception as exc:
            raise BrainError(f"Ollama request failed: {exc}") from exc

    def run(self, user_text: str, tools: list[dict[str, Any]], execute: Executor) -> str:
        ollama_tools = self._to_ollama_tools(tools)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ]

        for _ in range(MAX_ITERATIONS):
            message = self._chat(messages, ollama_tools)
            tool_calls = message.get("tool_calls") or []

            if not tool_calls:
                return (message.get("content") or "Done.").strip()

            messages.append(message)  # the assistant turn with its tool_calls
            for call in tool_calls:
                fn = call.get("function", {})
                name = fn.get("name", "")
                raw_args = fn.get("arguments", {})
                args = raw_args if isinstance(raw_args, dict) else _safe_json(raw_args)
                log.info("skill call: %s(%s)", name, args)
                result = execute(name, args)
                messages.append(
                    {
                        "role": "tool",
                        "content": result.summary,
                        # Ollama matches by name; include it for clarity.
                        "name": name,
                    }
                )

        return "Sorry — that needed too many steps, so I stopped."


def _safe_json(text: Any) -> dict[str, Any]:
    try:
        out = json.loads(text)
        return out if isinstance(out, dict) else {}
    except (TypeError, ValueError):
        return {}
