"""Traduit une action décidée par le modèle (coordonnées de la capture) en action réelle Windows."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

from ..vision.screen_capture import Capture
from . import window_manager as wm
from .input_backend import InputBackend, parse_keys

MAX_TYPE_CHARS = 2000
POINT_ACTIONS = {"click": ("left", 1), "double_click": ("left", 2), "right_click": ("right", 1)}
ACTION_TYPES = {*POINT_ACTIONS, "move", "type", "key", "scroll", "open_app", "focus_window", "wait", "finish"}


@dataclass
class ActionResult:
    ok: bool
    detail: str


def describe_action(a: dict[str, Any]) -> str:
    t = a.get("type")
    if t in POINT_ACTIONS or t == "move":
        label = {"click": "Clic", "double_click": "Double-clic", "right_click": "Clic droit", "move": "Déplacement"}[t]
        return f"{label} en ({a.get('x')}, {a.get('y')})"
    if t == "type":
        txt = str(a.get("text", ""))
        return f"Saisie de {len(txt)} caractère(s)"        # le contenu n'est pas recopié dans le journal
    if t == "key":
        return f"Touches {a.get('keys')}"
    if t == "scroll":
        return f"Défilement de {a.get('amount')} cran(s)"
    if t == "open_app":
        return f"Ouverture de « {a.get('name')} »"
    if t == "focus_window":
        return f"Mise au premier plan de « {a.get('title')} »"
    if t == "wait":
        return f"Attente de {a.get('seconds')} s"
    return f"Action {t}"


class ActionExecutor:
    def __init__(self, backend: InputBackend, sleep: Callable[[float], None] = time.sleep,
                 windows: wm.WindowManager | None = None, launcher: Callable[[str], str] = wm.launch) -> None:
        self.backend, self._sleep = backend, sleep
        self.windows = windows or wm.WindowManager()
        self._launch = launcher
        self.expected_cursor: tuple[int, int] | None = None

    def _to_real(self, a: dict, cap: Capture) -> tuple[int, int]:
        try:
            x, y = int(a["x"]), int(a["y"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("coordonnées x/y manquantes ou invalides") from None
        if not (0 <= x < cap.width and 0 <= y < cap.height):
            raise ValueError(f"coordonnées ({x}, {y}) hors de l'écran ({cap.width}×{cap.height})")
        return cap.origin_x + round(x * cap.scale), cap.origin_y + round(y * cap.scale)

    def execute(self, a: dict[str, Any], cap: Capture) -> ActionResult:
        t = a.get("type")
        try:
            if t in POINT_ACTIONS:
                rx, ry = self._to_real(a, cap); btn, n = POINT_ACTIONS[t]
                self.backend.click(rx, ry, btn, n); self.expected_cursor = (rx, ry)
            elif t == "move":
                rx, ry = self._to_real(a, cap); self.backend.move(rx, ry); self.expected_cursor = (rx, ry)
            elif t == "type":
                text = a.get("text")
                if not isinstance(text, str) or not text:
                    return ActionResult(False, "texte à saisir manquant")
                if len(text) > MAX_TYPE_CHARS:
                    return ActionResult(False, f"texte trop long (max {MAX_TYPE_CHARS})")
                self.backend.type_text(text)
            elif t == "key":
                self.backend.press(parse_keys(str(a.get("keys", ""))))
            elif t == "scroll":
                amount = int(a.get("amount", 0))
                if amount == 0 or abs(amount) > 50:
                    return ActionResult(False, "amount doit être un entier non nul (|amount| ≤ 50)")
                if "x" in a and "y" in a:
                    rx, ry = self._to_real(a, cap)
                else:
                    rx, ry = self.backend.cursor_pos()
                self.backend.scroll(rx, ry, -amount)      # amount > 0 = vers le bas
                self.expected_cursor = (rx, ry)
            elif t == "open_app":
                name = str(a.get("name", "")).strip()
                if not name:
                    return ActionResult(False, "nom d'application manquant")
                self._launch(name)
            elif t == "focus_window":
                title = str(a.get("title", "")).strip()
                got = self.windows.focus(title) if title else None
                if got is None:
                    return ActionResult(False, f"aucune fenêtre dont le titre contient « {title} »")
            elif t == "wait":
                secs = max(0.0, min(10.0, float(a.get("seconds", 1))))
                self._sleep(secs)
            else:
                return ActionResult(False, f"type d'action inconnu : {t!r}")
        except (ValueError, FileNotFoundError, OSError) as e:
            return ActionResult(False, str(e))
        return ActionResult(True, describe_action(a))
