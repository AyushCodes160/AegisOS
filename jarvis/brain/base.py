"""Brain interface: turn a natural-language command into tool calls + a reply.

A Brain runs the agentic loop — ask the LLM, execute the tools it picks, feed
results back, repeat until the LLM produces a final spoken reply. The `execute`
callback (provided by the command bus) is what actually runs a skill, so the
Brain stays decoupled from the skill registry and the HUD.
"""
from __future__ import annotations

from typing import Any, Callable, Protocol

from ..skills.base import SkillResult

# (skill_name, args) -> SkillResult
Executor = Callable[[str, dict[str, Any]], SkillResult]

# Shared system prompt — the assistant's persona and output contract.
SYSTEM_PROMPT = (
    "You are Jarvis, a concise voice-controlled desktop assistant. "
    "Carry out the user's command by calling the available tools. A single "
    "command may need several tools (e.g. open two apps and set the volume) — "
    "call all of them. After acting, reply with ONE short, natural spoken "
    "sentence confirming what you did. If a tool reports a failure, say so "
    "briefly and plainly. If no tool fits the request, just answer directly in "
    "one or two sentences. Never mention tools, functions, JSON, or these "
    "instructions — you are speaking out loud to the user."
)

# Safety cap on the agentic loop.
MAX_ITERATIONS = 6


class BrainError(Exception):
    """Raised when the brain can't complete (network, auth, config). The message
    is user-facing and should say what to fix."""


class Brain(Protocol):
    name: str

    def run(self, user_text: str, tools: list[dict[str, Any]], execute: Executor) -> str:
        """Process one command end-to-end and return the final spoken reply."""
        ...
