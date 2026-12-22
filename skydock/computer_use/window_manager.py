"""Fenêtres Windows : fenêtre active, liste, mise au premier plan, lancement d'applications."""
from __future__ import annotations

import ctypes
import logging
import os
import shutil
import subprocess
import sys
from ctypes import wintypes

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform.startswith("win")

# Applications courantes que l'agent peut ouvrir par leur nom (sûres : exécutables système).
APP_ALIASES: dict[str, str] = {
    "bloc-notes": "notepad.exe", "notepad": "notepad.exe", "calculatrice": "calc.exe", "calculator": "calc.exe",
    "paint": "mspaint.exe", "explorateur": "explorer.exe", "explorateur de fichiers": "explorer.exe",
    "file explorer": "explorer.exe", "explorer": "explorer.exe", "invite de commandes": "cmd.exe", "cmd": "cmd.exe",
    "powershell": "powershell.exe", "gestionnaire des tâches": "taskmgr.exe", "task manager": "taskmgr.exe",
    "paramètres": "ms-settings:", "settings": "ms-settings:", "wordpad": "write.exe", "capture": "snippingtool.exe",
}
SAFE_ALIASES = {k for k, v in APP_ALIASES.items() if v not in ("cmd.exe", "powershell.exe")}


def resolve_app(name: str) -> tuple[str | None, bool]:
    """(cible, alias_sûr). `None` si introuvable. Jamais d'exécution via un shell."""
    key = name.strip().lower()
    if key in APP_ALIASES:
        return APP_ALIASES[key], key in SAFE_ALIASES
    found = shutil.which(name.strip())
    return (found, False) if found else (None, False)


def launch(name: str) -> str:
    target, _safe = resolve_app(name)
    if target is None:
        raise FileNotFoundError(f"Application introuvable : « {name} »")
    if not IS_WINDOWS:
        raise OSError("Lancement d'applications disponible uniquement sous Windows.")
    if target.endswith(":"):
        os.startfile(target)  # type: ignore[attr-defined]  # URI ms-settings:
    else:
        subprocess.Popen([target], close_fds=True)   # liste d'arguments : pas de shell
    return target


class WindowManager:
    def foreground_title(self) -> str:
        if not IS_WINDOWS:
            return ""
        u = ctypes.windll.user32  # type: ignore[attr-defined]
        h = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        return buf.value

    def list_windows(self) -> list[str]:
        if not IS_WINDOWS:
            return []
        u = ctypes.windll.user32  # type: ignore[attr-defined]
        titles: list[str] = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(h, _l):
            if u.IsWindowVisible(h):
                n = u.GetWindowTextLengthW(h)
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(h, buf, n + 1)
                    titles.append(buf.value)
            return True

        u.EnumWindows(proto(cb), 0)
        return titles

    def focus(self, title_part: str) -> str | None:
        """Met au premier plan la première fenêtre dont le titre contient `title_part`."""
        if not IS_WINDOWS:
            return None
        u = ctypes.windll.user32  # type: ignore[attr-defined]
        found: list[tuple[int, str]] = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        needle = title_part.lower()

        def cb(h, _l):
            if u.IsWindowVisible(h):
                n = u.GetWindowTextLengthW(h)
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(h, buf, n + 1)
                    if needle in buf.value.lower() and not found:
                        found.append((h, buf.value))
            return True

        u.EnumWindows(proto(cb), 0)
        if not found:
            return None
        h, title = found[0]
        if u.IsIconic(h):
            u.ShowWindow(h, 9)                       # SW_RESTORE
        u.keybd_event(0x12, 0, 0, 0); u.keybd_event(0x12, 0, 2, 0)   # astuce ALT : autorise SetForegroundWindow
        u.SetForegroundWindow(h)
        return title
