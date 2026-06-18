"""Jarvis — a lightweight, cross-platform, voice-controlled desktop assistant.

Package layout (built in phases):
    jarvis.config       loading + validating config.yaml / .env        (Phase 1)
    jarvis.diagnostics  the self-diagnosing `jarvis doctor` command     (Phase 1)
    jarvis.cli          command-line entry point                        (Phase 1)
    jarvis.platform     per-OS implementation (macos / windows)         (Phase 1/4)
    jarvis.brain        command -> structured actions (Claude / Ollama) (Phase 2)
    jarvis.skills       plugin skills (open app, volume, search, ...)   (Phase 3)
    jarvis.voice        wake word, STT, TTS, audio capture              (Phase 5)
"""

__version__ = "0.1.0"
