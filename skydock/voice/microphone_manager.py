"""Capture micro (sounddevice, chargé à la demande) et détection de fin de parole par énergie."""
from __future__ import annotations

import array
import logging
import math
import threading
import time
from collections import deque
from typing import Callable, Iterator

log = logging.getLogger(__name__)
SAMPLE_RATE = 16000
BLOCK = 1600                      # 100 ms
SPEECH_RMS = 200                  # seuil d'énergie (int16) au-dessus duquel on considère qu'on parle
MIN_SPEECH_MS = 250


def rms(pcm: bytes) -> float:
    a = array.array("h"); a.frombytes(pcm[: len(pcm) // 2 * 2])
    return math.sqrt(sum(x * x for x in a) / len(a)) if a else 0.0


def sounddevice_available() -> bool:
    try:
        import sounddevice  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 — absent ou PortAudio manquant
        return False


def default_stream(device: str = "") -> Iterator[bytes]:
    """Génère des blocs int16 mono 16 kHz. Fermer le générateur ferme le micro."""
    import sounddevice as sd
    dev = device or None
    with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=BLOCK, device=dev) as stream:
        while True:
            data, _overflow = stream.read(BLOCK)
            yield bytes(data)


def record_utterance(stream_factory: Callable[[], Iterator[bytes]], stop: threading.Event, silence_ms: int = 1200,
                     max_s: int = 30, on_level: Callable[[float], None] | None = None,
                     speech_rms: float = SPEECH_RMS) -> bytes | None:
    """Enregistre jusqu'à `silence_ms` de silence après la parole, `max_s`, ou `stop`. None si rien n'a été dit."""
    chunks: list[bytes] = []
    pre_roll: deque[bytes] = deque(maxlen=3)
    spoke_ms = silent_ms = 0
    started = time.monotonic()
    gen = stream_factory()
    try:
        for block in gen:
            if stop.is_set():
                return None
            level = rms(block)
            if on_level:
                on_level(min(1.0, level / 4000))
            ms = len(block) // 2 * 1000 // SAMPLE_RATE
            if level >= speech_rms:
                if spoke_ms == 0:
                    chunks.extend(pre_roll)
                spoke_ms += ms; silent_ms = 0
            else:
                silent_ms += ms
            if spoke_ms > 0:
                chunks.append(block)
            else:
                pre_roll.append(block)
            if spoke_ms >= MIN_SPEECH_MS and silent_ms >= silence_ms:
                break
            if time.monotonic() - started > max_s or (spoke_ms == 0 and time.monotonic() - started > max_s / 2):
                break
    finally:
        close = getattr(gen, "close", None)
        if close:
            close()                                              # le micro est relâché dans tous les cas
    return b"".join(chunks) if spoke_ms >= MIN_SPEECH_MS else None
