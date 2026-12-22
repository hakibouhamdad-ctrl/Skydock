"""Capacité vision d'un modèle : déclarée (métadonnées), vérifiée (test réel), texte seul ou inconnue."""
from __future__ import annotations

import random
from enum import Enum

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
from PyQt6.QtGui import QColor, QImage

from .base import ModelInfo, Msg, Provider, ProviderError


class VisionState(str, Enum):
    VERIFIED = "verified"       # test réel réussi
    DECLARED = "declared"       # annoncée par les métadonnées du modèle (Ollama), non testée
    UNKNOWN = "unknown"         # impossible de savoir : ne PAS utiliser pour piloter l'écran
    TEXT_ONLY = "text_only"     # modèle textuel
    FAILED = "failed"           # le test réel a échoué

    @property
    def usable(self) -> bool:
        return self in (VisionState.VERIFIED, VisionState.DECLARED)

    @property
    def label(self) -> str:
        return {"verified": "Vision vérifiée ✓", "declared": "Vision déclarée par le modèle",
                "unknown": "Vision non confirmée", "text_only": "Texte uniquement — ne comprend pas les captures",
                "failed": "Test de vision échoué — ne comprend pas les captures"}[self.value]


def verify_key(mode: str, provider: str, model: str) -> str:
    return f"{mode}:{provider}:{model}"


def vision_state(info: ModelInfo | None, verified: dict[str, bool], key: str) -> VisionState:
    if key in verified:
        return VisionState.VERIFIED if verified[key] else VisionState.FAILED
    if info is not None:
        if info.vision is True:
            return VisionState.DECLARED
        if info.vision is False:
            return VisionState.TEXT_ONLY
    return VisionState.UNKNOWN


_COLORS = {"red": QColor(220, 30, 30), "blue": QColor(30, 60, 220), "green": QColor(30, 170, 60), "yellow": QColor(240, 220, 20)}


def _solid_png(color: QColor, size: int = 112) -> bytes:
    img = QImage(size, size, QImage.Format.Format_RGB32)
    img.fill(color)
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def verify_vision(provider: Provider, model: str, timeout: float = 120.0) -> tuple[bool | None, str]:
    """Test réel : on montre deux images unies de couleurs tirées au hasard et on exige les bonnes réponses."""
    names = random.sample(list(_COLORS), 2)
    for name in names:
        try:
            answer = provider.chat(model, [Msg("user", "What is the main color of this image? Answer with exactly one English word.",
                                               [_solid_png(_COLORS[name])])], timeout=timeout, max_tokens=16)
        except ProviderError as e:
            return None, f"Test impossible : {e}"
        if name not in answer.lower():
            return False, f"Le modèle n'a pas reconnu la couleur de l'image (attendu : {name})."
    return True, "Le modèle décrit correctement des images : vision confirmée."
