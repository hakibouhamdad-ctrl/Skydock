"""Réponse vocale facultative via la synthèse Windows (System.Speech, hors ligne, sans dépendance)."""
from __future__ import annotations

import logging
import subprocess
import sys

log = logging.getLogger(__name__)
SCRIPT = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.Speak($env:SKYDOCK_TTS_TEXT)")


def build_command() -> list[str]:
    # Le texte passe par une variable d'environnement : aucune injection possible dans la commande PowerShell.
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", SCRIPT]


class SpeechOutput:
    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None

    @staticmethod
    def available() -> bool:
        return sys.platform.startswith("win")

    def speak(self, text: str) -> bool:
        text = text.strip()[:1500]
        if not text or not self.available():
            return False
        self.stop()
        import os
        env = dict(os.environ, SKYDOCK_TTS_TEXT=text)
        flags = 0x08000000 if sys.platform.startswith("win") else 0        # CREATE_NO_WINDOW
        try:
            self._proc = subprocess.Popen(build_command(), env=env, creationflags=flags,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            log.exception("synthèse vocale impossible")
            return False

    def stop(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
        self._proc = None
