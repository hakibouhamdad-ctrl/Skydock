"""Aides Win32 (ctypes) pour l'Island — adapté de « Windows Island » (MIT, voir NOTICE).

Différences avec la base d'origine : l'acrylique est supprimé (le fond de l'Island doit
être noir pur, pas semi-transparent), et on ajoute `keep_topmost` et `set_no_activate`.
Toutes les fonctions sont des no-op hors Windows.
"""
from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform.startswith("win")

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_APPWINDOW = 0x00040000
HWND_TOPMOST = -1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x0001, 0x0002, 0x0010, 0x0040


def _user32():
    if not IS_WINDOWS:
        return None
    try:
        u = ctypes.windll.user32  # type: ignore[attr-defined]
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        u.GetWindowLongW.restype = ctypes.c_long
        u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        u.SetWindowLongW.restype = ctypes.c_long
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.SetWindowPos.restype = wintypes.BOOL
        return u
    except Exception:
        log.exception("user32 indisponible")
        return None


def _modify_exstyle(hwnd: int, add: int = 0, remove: int = 0) -> bool:
    u = _user32()
    if u is None:
        return False
    try:
        h = wintypes.HWND(hwnd)
        ex = u.GetWindowLongW(h, GWL_EXSTYLE)
        ex = (ex | add) & ~remove
        u.SetWindowLongW(h, GWL_EXSTYLE, ex)
        return True
    except Exception:
        log.exception("modification du style étendu échouée")
        return False


def hide_from_taskbar(hwnd: int) -> bool:
    return _modify_exstyle(hwnd, add=WS_EX_TOOLWINDOW, remove=WS_EX_APPWINDOW)


def set_no_activate(hwnd: int, value: bool) -> bool:
    """Compact : cliquer l'Island ne vole pas le focus. Étendu : il peut recevoir le clavier."""
    return _modify_exstyle(hwnd, add=WS_EX_NOACTIVATE if value else 0,
                           remove=0 if value else WS_EX_NOACTIVATE)


def set_click_through(hwnd: int, value: bool) -> bool:
    return _modify_exstyle(hwnd, add=WS_EX_TRANSPARENT if value else 0,
                           remove=0 if value else WS_EX_TRANSPARENT)


def keep_topmost(hwnd: int) -> bool:
    """Ré-affirme TOPMOST sans activer ni déplacer la fenêtre."""
    u = _user32()
    if u is None:
        return False
    try:
        return bool(u.SetWindowPos(wintypes.HWND(hwnd), wintypes.HWND(HWND_TOPMOST), 0, 0, 0, 0,
                                   SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))
    except Exception:
        log.exception("keep_topmost échoué")
        return False
