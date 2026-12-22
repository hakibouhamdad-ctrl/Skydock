"""Garde-fou : décide si une action est autorisée, doit être confirmée par l'utilisateur, ou est refusée."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..config import ComputerUseConfig
from ..computer_use import window_manager as wm
from ..computer_use.input_backend import VK, parse_keys

DANGEROUS_COMBOS = {"alt+f4", "ctrl+shift+delete", "shift+delete", "win+r", "ctrl+shift+esc", "win+x"}
DENIED_COMBOS = {"ctrl+alt+delete", "ctrl+alt+del"}
SENSITIVE_TITLE = re.compile(
    r"(password|mot de passe|passcode|connexion|se connecter|login|sign[ -]?in|paiement|payment|checkout|"
    r"banque|bank|paypal|wallet|portefeuille|virement|identifiant|credentials|invite de commandes|"
    r"powershell|terminal|command prompt|cmd\.exe|regedit|registre)", re.I)
CARD_NUMBER = re.compile(r"\b(?:\d[ -]?){13,19}\b")


@dataclass
class Verdict:
    level: str            # allow | confirm | deny
    reason: str = ""


def _norm(keys: str) -> str:
    return "+".join(p.strip().lower() for p in keys.split("+"))


class ActionGuard:
    def __init__(self, cfg: ComputerUseConfig) -> None:
        self.cfg = cfg

    def assess(self, action: dict[str, Any], window_title: str = "") -> Verdict:
        t = action.get("type")
        # --- refus catégoriques (jamais exécutés, même avec confirmation)
        if t == "key":
            combo = _norm(str(action.get("keys", "")))
            if combo in DENIED_COMBOS:
                return Verdict("deny", f"La combinaison {combo} est interdite pour l'agent.")
        if t == "type" and isinstance(action.get("text"), str) and len(action["text"]) > 2000:
            return Verdict("deny", "Texte trop long.")
        if t in ("finish", "wait"):
            return Verdict("allow")
        if self.cfg.confirm_all:
            return Verdict("confirm", "Mode « tout confirmer » activé.")
        if not self.cfg.confirm_sensitive:
            return Verdict("allow")
        # --- actions sensibles
        if str(action.get("risk", "")).lower() == "high":
            return Verdict("confirm", str(action.get("risk_reason") or "L'agent juge cette action risquée ou irréversible."))
        if t == "key":
            combo = _norm(str(action.get("keys", "")))
            if combo in DANGEROUS_COMBOS:
                return Verdict("confirm", f"Raccourci sensible : {combo}.")
        if t == "type":
            text = str(action.get("text", ""))
            if SENSITIVE_TITLE.search(window_title or ""):
                return Verdict("confirm", f"Saisie dans une fenêtre sensible (« {window_title[:60]} »).")
            if CARD_NUMBER.search(text) or re.search(r"(?i)\b(password|mot de passe)\b\s*[:=]", text):
                return Verdict("confirm", "Le texte ressemble à un numéro de carte ou à un mot de passe.")
        if t == "open_app":
            _target, safe = wm.resolve_app(str(action.get("name", "")))
            if not safe:
                return Verdict("confirm", f"Lancement de « {action.get('name')} » (programme hors liste sûre).")
        return Verdict("allow")
