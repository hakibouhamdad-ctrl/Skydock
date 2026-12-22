"""Métadonnées visuelles des états de l'Island."""
from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtGui import QColor

from ..core.states import AgentState


@dataclass(frozen=True)
class StateMeta:
    key: str
    label: str          # libellé français
    color: QColor


STATE_META: dict[AgentState, StateMeta] = {
    AgentState.IDLE: StateMeta("idle", "Prêt", QColor(235, 235, 240)),
    AgentState.LISTENING: StateMeta("listening", "Écoute…", QColor(96, 165, 250)),
    AgentState.THINKING: StateMeta("thinking", "Réflexion…", QColor(167, 139, 250)),
    AgentState.WORKING: StateMeta("working", "En cours", QColor(64, 200, 220)),
    AgentState.PAUSED: StateMeta("paused", "En pause", QColor(255, 184, 76)),
    AgentState.SUCCESS: StateMeta("success", "Terminé", QColor(72, 207, 144)),
    AgentState.ERROR: StateMeta("error", "Erreur", QColor(244, 95, 95)),
}


def meta(state: AgentState) -> StateMeta:
    return STATE_META[state]
