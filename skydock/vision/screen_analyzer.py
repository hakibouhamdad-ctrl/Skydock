"""Analyse d'écran : détection de changements (locale, sans IA) et description par le modèle vision."""
from __future__ import annotations

from ..ai.base import Msg, Provider
from .screen_capture import Capture

CELL_DIFF = 14              # écart de niveau de gris (0-255) pour qu'une cellule compte comme modifiée
CHANGED_FRACTION = 0.004    # ≥ 0,4 % de cellules modifiées = « l'écran a changé »


def changed_fraction(a: Capture, b: Capture) -> float:
    if len(a.thumb) != len(b.thumb) or not a.thumb:
        return 1.0
    diff = sum(1 for x, y in zip(a.thumb, b.thumb) if abs(x - y) > CELL_DIFF)
    return diff / len(a.thumb)


def screen_changed(a: Capture, b: Capture) -> bool:
    return changed_fraction(a, b) >= CHANGED_FRACTION


def describe_screen(provider: Provider, model: str, cap: Capture, question: str = "", timeout: float = 120.0) -> str:
    """Analyse à la demande : décrit les fenêtres et éléments visibles (ou répond à `question`)."""
    prompt = (question.strip() or "Décris précisément ce qui est affiché : fenêtres ouvertes, application au premier plan, "
                                  "éléments importants et texte lisible.") + "\nRéponds en français, de façon concise."
    return provider.chat(model, [Msg("user", prompt, [cap.png])], timeout=timeout, max_tokens=700)
