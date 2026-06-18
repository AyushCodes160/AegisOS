"""Tests for the pure logic in the voice layer (no audio hardware / ML deps).

The heavy imports (sounddevice, faster-whisper, openwakeword) are lazy, so these
exercise device selection and config resolution without them installed.
"""
from __future__ import annotations

from types import SimpleNamespace

from jarvis.voice import audio
from jarvis.voice.stt import select_device


def _cfg(device="auto", compute="auto", input_device=None):
    return SimpleNamespace(
        voice=SimpleNamespace(
            stt=SimpleNamespace(device=device, compute_type=compute, model="base"),
            audio=SimpleNamespace(input_device=input_device, sample_rate=16000),
        )
    )


def test_select_device_auto_falls_back_to_cpu_int8_without_cuda():
    # ctranslate2 isn't installed here, so the CUDA probe returns 0 -> CPU.
    device, compute = select_device(_cfg("auto", "auto"))
    assert device == "cpu"
    assert compute == "int8"


def test_select_device_cuda_requested_but_unavailable_uses_cpu():
    device, compute = select_device(_cfg("cuda", "auto"))
    assert device == "cpu"          # no CUDA on this machine
    assert compute == "int8"        # auto compute for CPU


def test_select_device_respects_explicit_compute_type():
    device, compute = select_device(_cfg("cpu", "float16"))
    assert device == "cpu"
    assert compute == "float16"     # explicit choice honored


def test_resolve_input_device_none_is_default():
    # None means "system default" and must not require sounddevice.
    assert audio.resolve_input_device(_cfg(input_device=None)) is None
