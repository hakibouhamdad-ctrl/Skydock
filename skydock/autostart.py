"""Démarrage automatique avec Windows (HKCU\\...\\Run) — adapté de « Windows Island » (MIT)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from . import paths

log = logging.getLogger(__name__)
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_VALUE = "Skydock"


def _command() -> str:
    if paths.is_frozen():
        return f'"{sys.executable}" --background'
    return f'"{sys.executable}" "{Path(__file__).resolve().parents[1] / "main.py"}" --background'


def is_enabled() -> bool:
    if not sys.platform.startswith("win"):
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            return bool(winreg.QueryValueEx(k, REG_VALUE)[0])
    except OSError:
        return False


def set_enabled(enabled: bool) -> bool:
    if not sys.platform.startswith("win"):
        log.info("démarrage automatique : ignoré hors Windows")
        return False
    try:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, REG_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, REG_VALUE, 0, winreg.REG_SZ, _command())
            else:
                try:
                    winreg.DeleteValue(k, REG_VALUE)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        log.exception("mise à jour du registre échouée")
        return False
