"""Text-to-speech: Piper (neural, local) with an OS-voice fallback.

The OS voice (macOS `say`, Windows SAPI) is the dependable fallback and works
with zero downloads — so Jarvis can always talk even if the Piper model isn't
present. Piper is used only when configured AND its voice model is on disk.
"""
from __future__ import annotations

import logging
import subprocess
from typing import Any

from .. import paths, platform

log = logging.getLogger(__name__)


def _piper_model_paths(voice_name: str):
    """Expected (onnx, json) locations for a Piper voice under models/piper/."""
    base = paths.MODELS_DIR / "piper"
    return base / f"{voice_name}.onnx", base / f"{voice_name}.onnx.json"


class OSVoice:
    """Fallback TTS using the operating system's built-in voice."""

    def speak(self, text: str) -> None:
        if not text:
            return
        try:
            if platform.is_macos():
                subprocess.run(["say", text], check=False, timeout=60)
            elif platform.is_windows():
                # PowerShell + System.Speech (always present on Windows).
                ps = (
                    "Add-Type -AssemblyName System.Speech; "
                    "(New-Object System.Speech.Synthesis.SpeechSynthesizer)"
                    f".Speak([Console]::In.ReadToEnd())"
                )
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps],
                    input=text, text=True, check=False, timeout=60,
                )
            else:  # Linux / unknown — last resort
                log.info("TTS (no OS voice): %s", text)
        except Exception as exc:  # never let speech crash the loop
            log.warning("OS TTS failed (%s); text was: %s", exc, text)


class PiperVoiceTTS:
    """Neural TTS via Piper. Falls back to OS voice on any problem."""

    def __init__(self, voice_name: str) -> None:
        self._voice_name = voice_name
        self._voice = None
        self._os = OSVoice()
        self._ok = True  # flips False if Piper is unusable; then we use OS voice

    def _ensure_voice(self) -> bool:
        if self._voice is not None:
            return True
        if not self._ok:
            return False
        onnx, _json = _piper_model_paths(self._voice_name)
        if not onnx.exists():
            log.warning(
                "Piper voice '%s' not found at %s; using the OS voice. Download "
                "it with scripts/setup_* or set voice.tts.engine: os.",
                self._voice_name, onnx,
            )
            self._ok = False
            return False
        try:
            from piper import PiperVoice

            self._voice = PiperVoice.load(str(onnx))
            return True
        except Exception as exc:
            log.warning("Piper load failed (%s); using the OS voice.", exc)
            self._ok = False
            return False

    def speak(self, text: str) -> None:
        if not text:
            return
        if not self._ensure_voice():
            self._os.speak(text)
            return
        try:
            import numpy as np
            import sounddevice as sd

            chunks = [
                np.frombuffer(b, dtype=np.int16)
                for b in self._voice.synthesize_stream_raw(text)
            ]
            if not chunks:
                self._os.speak(text)
                return
            samples = np.concatenate(chunks)
            rate = getattr(getattr(self._voice, "config", None), "sample_rate", 22050)
            sd.play(samples, rate)
            sd.wait()
        except Exception as exc:
            log.warning("Piper synth/playback failed (%s); using OS voice.", exc)
            self._os.speak(text)


def get_tts(config: Any):
    """Build the configured TTS engine."""
    if config.voice.tts.engine == "os":
        return OSVoice()
    return PiperVoiceTTS(config.voice.tts.piper_voice)
