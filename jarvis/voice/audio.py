"""Microphone capture via sounddevice (PortAudio) — NOT PyAudio, per spec.

Provides a 16 kHz mono int16 input stream and a simple energy-based utterance
recorder (record until trailing silence). Heavy imports (sounddevice, numpy) are
lazy so the rest of the app imports without them installed.
"""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)

SAMPLE_RATE = 16_000          # what faster-whisper and openWakeWord expect
FRAME_SAMPLES = 1280          # 80 ms @ 16 kHz — openWakeWord's frame size
CHANNELS = 1


class AudioError(Exception):
    """Raised on mic/PortAudio problems, with an actionable message."""


def resolve_input_device(config: Any):
    """Map config.voice.audio.input_device (None | int | name) to a device id."""
    want = getattr(config.voice.audio, "input_device", None)
    if want is None:
        return None  # system default
    try:
        import sounddevice as sd
    except ImportError as exc:  # pragma: no cover
        raise AudioError("sounddevice not installed (pip install sounddevice).") from exc
    if isinstance(want, int):
        return want
    # Match by (sub)string name.
    for idx, dev in enumerate(sd.query_devices()):
        if dev.get("max_input_channels", 0) > 0 and str(want).lower() in dev["name"].lower():
            return idx
    log.warning("input device %r not found; using system default", want)
    return None


def open_input_stream(config: Any):
    """Open a 16 kHz mono int16 InputStream. Caller must use it as a context
    manager and read frames via `read_frame`."""
    try:
        import sounddevice as sd
    except ImportError as exc:  # pragma: no cover
        raise AudioError(
            "sounddevice not installed. macOS: pip install sounddevice. "
            "Windows: same (it bundles PortAudio)."
        ) from exc
    try:
        return sd.InputStream(
            samplerate=SAMPLE_RATE,
            blocksize=FRAME_SAMPLES,
            channels=CHANNELS,
            dtype="int16",
            device=resolve_input_device(config),
        )
    except Exception as exc:  # PortAudioError and friends
        raise AudioError(
            f"Could not open the microphone: {exc}. Check OS mic permissions "
            "and that an input device exists (`jarvis doctor` lists devices)."
        ) from exc


def read_frame(stream):
    """Read one FRAME_SAMPLES int16 frame from an open stream. Returns a 1-D
    numpy int16 array."""
    frame, _overflowed = stream.read(FRAME_SAMPLES)
    return frame.reshape(-1)  # (FRAME_SAMPLES, 1) -> (FRAME_SAMPLES,)


def _rms(frame) -> float:
    import numpy as np

    if frame.size == 0:
        return 0.0
    # int16 RMS normalized to 0..1.
    return float(np.sqrt(np.mean((frame.astype(np.float32) / 32768.0) ** 2)))


def record_utterance(
    stream,
    *,
    silence_threshold: float = 0.012,
    max_seconds: float = 10.0,
    silence_seconds: float = 0.8,
    start_timeout: float = 5.0,
):
    """Record one spoken utterance from an already-open stream.

    Waits up to `start_timeout` for speech to begin, then records until
    `silence_seconds` of trailing quiet (or `max_seconds`). Returns a float32
    numpy array at 16 kHz suitable for faster-whisper, or None if nothing was
    said within the timeout.
    """
    import numpy as np

    frames: list = []
    started = False
    silent_frames = 0
    frames_per_sec = SAMPLE_RATE / FRAME_SAMPLES
    silence_limit = int(silence_seconds * frames_per_sec)
    max_frames = int(max_seconds * frames_per_sec)
    start_limit = int(start_timeout * frames_per_sec)
    waited = 0

    while True:
        frame = read_frame(stream)
        energy = _rms(frame)

        if not started:
            if energy >= silence_threshold:
                started = True
                frames.append(frame)
            else:
                waited += 1
                if waited >= start_limit:
                    return None  # user never spoke
            continue

        frames.append(frame)
        silent_frames = silent_frames + 1 if energy < silence_threshold else 0
        if silent_frames >= silence_limit or len(frames) >= max_frames:
            break

    audio = np.concatenate(frames).astype(np.float32) / 32768.0
    return audio
