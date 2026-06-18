"""The voice run loop — the same pipeline as typed input, fed by the mic.

    wake word ("Hey Jarvis")  ->  record utterance  ->  STT  ->  command bus
                                                                     |
                              TTS speaks the reply  <----------------+

Push-to-talk (Enter) is supported when the wake word is disabled. Everything
flows through CommandBus.handle, so it's the exact same path `jarvis text` uses.
"""
from __future__ import annotations

import logging
from typing import Any

from ..bus import CommandBus
from . import audio
from .stt import Transcriber
from .tts import get_tts
from .wakeword import WakeWordDetector

log = logging.getLogger(__name__)


class VoiceLoop:
    def __init__(self, config: Any, bus: CommandBus, presenter: Any) -> None:
        self._config = config
        self._bus = bus
        self._presenter = presenter
        self._stt = Transcriber(config)
        self._tts = get_tts(config)
        self._use_wake = config.voice.wake_word.enabled
        self._wake = WakeWordDetector(config) if self._use_wake else None
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        """Block, listening and responding, until stop() or Ctrl-C."""
        self._presenter.set_state("idle")
        if self._use_wake:
            self._presenter.say('Listening for "Hey Jarvis"')
            self._presenter.log_sys("Runtime started · wake word armed", tag="sys")
        else:
            self._presenter.log_sys("Runtime started · push-to-talk", tag="sys")

        try:
            with audio.open_input_stream(self._config) as stream:
                while not self._stop:
                    if self._use_wake and not self._await_wake(stream):
                        continue
                    self._handle_one_utterance(stream)
        except audio.AudioError as exc:
            self._presenter.set_state("idle")
            self._presenter.say(str(exc), caret=False)
            log.error("voice loop aborted: %s", exc)
        except KeyboardInterrupt:  # pragma: no cover
            log.info("voice loop interrupted by user")

    def _await_wake(self, stream) -> bool:
        """Listen for the wake word. Returns True when it fires."""
        self._presenter.set_state("idle")
        while not self._stop:
            frame = audio.read_frame(stream)
            if self._wake.detected(frame):
                self._wake.reset()
                return True
        return False

    def _handle_one_utterance(self, stream) -> None:
        self._presenter.set_state("listening")
        self._presenter.say("Listening…")
        clip = audio.record_utterance(stream)
        if clip is None:
            self._presenter.set_state("idle")
            self._presenter.say('Listening for "Hey Jarvis"' if self._use_wake else "Ready.")
            return

        self._presenter.set_state("thinking")
        self._presenter.say("Transcribing…")
        text = self._stt.transcribe(clip)
        if not text.strip():
            self._presenter.set_state("idle")
            self._presenter.say("Sorry, I didn't catch that.", caret=False)
            return

        # Same pipeline as typed input: the bus drives the presenter states.
        response = self._bus.handle(text)

        # Speak the final reply out loud (the bus only renders it visually).
        if response.reply:
            self._presenter.set_state("speaking")
            self._tts.speak(response.reply)

        self._presenter.set_state("idle")
        if self._use_wake:
            self._presenter.say('Listening for "Hey Jarvis"')
