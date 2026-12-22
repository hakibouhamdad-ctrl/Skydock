"""Service vocal : micro → transcription → instruction. Le micro n'est actif que pendant l'état LISTENING."""
from __future__ import annotations

import logging
import threading
from typing import Callable, Iterator

from PyQt6.QtCore import QObject, pyqtSignal

from ..config import Settings
from ..core.async_utils import run_async
from ..core.engine import Engine
from ..core.states import AgentState
from . import microphone_manager as mic
from .speech_recognition import SpeechRecognizer, faster_whisper_available

log = logging.getLogger(__name__)


class VoiceService(QObject):
    listening_changed = pyqtSignal(bool)
    transcript = pyqtSignal(str)
    error = pyqtSignal(str)
    availability_changed = pyqtSignal()

    def __init__(self, settings: Settings, engine: Engine,
                 stream_factory: Callable[[], Iterator[bytes]] | None = None,
                 recognizer_factory: Callable[[str, str], SpeechRecognizer] | None = None,
                 available: Callable[[], bool] | None = None) -> None:
        super().__init__()
        self.settings, self.engine = settings, engine
        self._stream_factory = stream_factory
        self._rec_factory = recognizer_factory or (lambda size, lang: SpeechRecognizer(size, lang))
        self._available = available
        self._recognizer: SpeechRecognizer | None = None
        self._stop = threading.Event()
        self._listening = False

    @property
    def listening(self) -> bool:
        return self._listening

    def availability(self) -> tuple[bool, str]:
        if not self.settings.voice.enabled:
            return False, "La commande vocale est désactivée dans les paramètres."
        if self._available is not None:
            ok = self._available()
        else:
            ok = mic.sounddevice_available() and faster_whisper_available()
        if not ok:
            return False, "Composants vocaux absents (sounddevice / faster-whisper) : voir le README."
        return True, "Prêt"

    def toggle(self) -> None:
        self.stop() if self._listening else self.start()

    def start(self) -> bool:
        ok, why = self.availability()
        if not ok:
            self.error.emit(why); return False
        if self._listening:
            return True
        if self.engine.busy:
            self.error.emit("Une tâche est en cours : arrêtez-la avant de dicter une nouvelle instruction.")
            return False
        self._listening = True
        self._stop.clear()
        self.engine.set_external_state(AgentState.LISTENING, "Je vous écoute")
        self.listening_changed.emit(True)
        v = self.settings.voice
        factory = self._stream_factory or (lambda d=v.input_device: mic.default_stream(d))

        def work():
            pcm = mic.record_utterance(factory, self._stop, v.silence_ms, v.max_record_s)
            if pcm is None:
                return None
            self.engine.set_external_state(AgentState.THINKING, "Transcription…")
            if self._recognizer is None or (self._recognizer.model_size, self._recognizer.language) != (v.whisper_model, v.language):
                self._recognizer = self._rec_factory(v.whisper_model, v.language)
            return self._recognizer.transcribe(pcm)

        run_async(work, self._finished)
        return True

    def stop(self) -> None:
        """Interrompt l'écoute immédiatement (le micro est relâché par record_utterance)."""
        self._stop.set()

    def _finished(self, text, err) -> None:
        was_cancelled = self._stop.is_set()
        self._listening = False
        self.listening_changed.emit(False)
        self.engine.set_external_state(AgentState.IDLE, "")
        if err is not None:
            log.warning("échec vocal : %s", err)
            self.error.emit(f"Reconnaissance vocale impossible : {err}")
        elif text and not was_cancelled:
            self.transcript.emit(text)
        elif text is None and not was_cancelled:
            self.error.emit("Je n'ai rien entendu.")

    def release(self) -> None:
        self.stop()
        if self._recognizer is not None:
            self._recognizer.release()
