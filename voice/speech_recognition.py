"""Transcription locale (faster-whisper, chargé à la demande puis libérable)."""
from __future__ import annotations

import logging
import threading
from typing import Any, Callable

log = logging.getLogger(__name__)


def faster_whisper_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


class SpeechRecognizer:
    def __init__(self, model_size: str = "base", language: str = "fr",
                 model_factory: Callable[[str], Any] | None = None) -> None:
        self.model_size, self.language = model_size, language
        self._factory = model_factory or self._default_factory
        self._model: Any = None
        self._lock = threading.Lock()

    @staticmethod
    def _default_factory(size: str) -> Any:
        from faster_whisper import WhisperModel      # import lourd : uniquement à la première transcription
        return WhisperModel(size, device="cpu", compute_type="int8")

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def transcribe(self, pcm16: bytes) -> str:
        with self._lock:
            if self._model is None:
                self._model = self._factory(self.model_size)     # peut télécharger le modèle (1re utilisation)
            audio = _to_float32(pcm16)
            hint = ("Instruction à un assistant informatique : ouvre le Bloc-notes, Chrome, l'Explorateur de fichiers, "
                    "les Paramètres, clique, écris, ferme la fenêtre.") if self.language == "fr" else None
            segments, _info = self._model.transcribe(audio, language=self.language or None, beam_size=5, vad_filter=True,
                                                     condition_on_previous_text=False, initial_prompt=hint)
            return " ".join(seg.text.strip() for seg in segments).strip()

    def release(self) -> None:
        with self._lock:
            self._model = None                                   # libère la RAM du modèle


def _to_float32(pcm16: bytes):
    import numpy as np
    audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak > 0.01:                                  # micro trop faible : on remonte le niveau (×8 max)
        audio = audio * min(8.0, 0.9 / peak)
    return audio
