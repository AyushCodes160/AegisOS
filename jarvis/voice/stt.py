"""Speech-to-text via faster-whisper.

Auto-selects CUDA on the RTX 3050 (Windows) and CPU/int8 on the Mac, and logs
the chosen device. The model is loaded once and reused.
"""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)


class STTError(Exception):
    """Raised when STT can't initialize, with an actionable message."""


def select_device(config: Any) -> tuple[str, str]:
    """Return (device, compute_type) honoring config but auto-detecting CUDA.

    config.voice.stt.device:  auto | cuda | cpu
    config.voice.stt.compute_type: auto | int8 | float16
    Pure logic (no heavy imports beyond a CUDA probe) so it's unit-testable.
    """
    want_device = config.voice.stt.device
    want_compute = config.voice.stt.compute_type

    cuda_count = 0
    try:
        import ctranslate2

        cuda_count = ctranslate2.get_cuda_device_count()
    except Exception:
        cuda_count = 0

    if want_device == "cuda":
        device = "cuda" if cuda_count > 0 else "cpu"
    elif want_device == "cpu":
        device = "cpu"
    else:  # auto
        device = "cuda" if cuda_count > 0 else "cpu"

    if want_compute != "auto":
        compute = want_compute
    else:
        # float16 is fast on GPU; int8 keeps CPU light (good for the 8GB Mac).
        compute = "float16" if device == "cuda" else "int8"

    return device, compute


class Transcriber:
    """Wraps a faster-whisper model. Loads lazily on first use."""

    def __init__(self, config: Any) -> None:
        self._config = config
        self._model = None
        self._device = None

    def _ensure_model(self) -> None:
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover
            raise STTError(
                "faster-whisper not installed. Run: pip install faster-whisper "
                "(or re-run scripts/setup_*)."
            ) from exc

        device, compute = select_device(self._config)
        model_size = self._config.voice.stt.model  # tiny | base | small
        log.info("loading whisper '%s' on %s (%s)", model_size, device, compute)
        try:
            self._model = WhisperModel(model_size, device=device, compute_type=compute)
            self._device = device
        except Exception as exc:
            # Most common on Windows: CUDA requested but libs missing. Fall back.
            if device == "cuda":
                log.warning("CUDA load failed (%s); falling back to CPU/int8", exc)
                self._model = WhisperModel(model_size, device="cpu", compute_type="int8")
                self._device = "cpu"
            else:
                raise STTError(f"Could not load the STT model: {exc}") from exc

    @property
    def device(self) -> str | None:
        return self._device

    def transcribe(self, audio) -> str:
        """Transcribe a float32 16 kHz numpy array to text."""
        self._ensure_model()
        segments, _info = self._model.transcribe(audio, language="en", beam_size=1)
        return " ".join(seg.text.strip() for seg in segments).strip()
