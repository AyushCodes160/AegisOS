"""Wake-word detection via openWakeWord ("Hey Jarvis").

CPU-light and cross-platform. Feed it 80 ms (1280-sample) int16 frames; it
returns a score per model. Models download on first setup (scripts/setup_*).
"""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)


class WakeWordError(Exception):
    """Raised when the wake-word model can't load, with an actionable message."""


class WakeWordDetector:
    def __init__(self, config: Any) -> None:
        self._model_name = config.voice.wake_word.model  # e.g. "hey_jarvis"
        self._threshold = config.voice.wake_word.threshold
        self._model = None

    def _ensure_model(self) -> None:
        if self._model is not None:
            return
        try:
            from openwakeword.model import Model
        except ImportError as exc:  # pragma: no cover
            raise WakeWordError(
                "openwakeword not installed. Run: pip install openwakeword "
                "(or re-run scripts/setup_*)."
            ) from exc
        try:
            # onnx backend is the cross-platform default (no tflite runtime).
            self._model = Model(
                wakeword_models=[self._model_name], inference_framework="onnx"
            )
        except Exception as exc:
            raise WakeWordError(
                f"Could not load wake-word model '{self._model_name}': {exc}. "
                "Download models with scripts/setup_*, or set voice.wake_word."
                "enabled: false to use push-to-talk only."
            ) from exc

    def detected(self, frame) -> bool:
        """Feed one int16 frame; return True if the wake word just fired."""
        self._ensure_model()
        scores = self._model.predict(frame)
        # scores maps model-name -> probability; match our model loosely.
        for name, score in scores.items():
            if self._model_name in name and score >= self._threshold:
                return True
        return False

    def reset(self) -> None:
        """Clear the internal audio buffer after a trigger to avoid re-firing."""
        if self._model is not None and hasattr(self._model, "reset"):
            try:
                self._model.reset()
            except Exception:  # pragma: no cover
                pass
