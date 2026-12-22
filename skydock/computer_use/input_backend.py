"""Entrées clavier/souris. Implémentation Windows par SendInput (ctypes, aucune dépendance)."""
from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from typing import Protocol

IS_WINDOWS = sys.platform.startswith("win")

VK = {"enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20, "backspace": 0x08,
      "delete": 0x2E, "del": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
      "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "insert": 0x2D, "capslock": 0x14,
      "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B, "meta": 0x5B}
EXTENDED = {0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x5B}


def parse_keys(spec: str) -> list[int]:
    """« ctrl+shift+s » → liste de codes VK. Lève ValueError pour toute touche inconnue."""
    out: list[int] = []
    for part in (p.strip().lower() for p in spec.split("+")):
        if not part:
            raise ValueError("combinaison vide")
        if part in VK:
            out.append(VK[part])
        elif len(part) == 1 and part.isalnum():
            out.append(ord(part.upper()))
        elif part[0] == "f" and part[1:].isdigit() and 1 <= int(part[1:]) <= 12:
            out.append(0x70 + int(part[1:]) - 1)
        else:
            raise ValueError(f"touche inconnue : « {part} »")
    return out


class InputBackend(Protocol):
    def move(self, x: int, y: int) -> None: ...
    def click(self, x: int, y: int, button: str = "left", count: int = 1) -> None: ...
    def type_text(self, text: str) -> None: ...
    def press(self, vks: list[int]) -> None: ...
    def scroll(self, x: int, y: int, notches: int) -> None: ...
    def cursor_pos(self) -> tuple[int, int]: ...


if IS_WINDOWS or True:        # structures déclarées partout (ctypes pur) ; utilisées seulement sous Windows
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
MOUSEEVENTF = {"left": (0x2, 0x4), "right": (0x8, 0x10), "middle": (0x20, 0x40)}
MOUSEEVENTF_WHEEL = 0x800


class WindowsInput:
    def __init__(self) -> None:
        if not IS_WINDOWS:
            raise OSError("Le contrôle clavier/souris n'est disponible que sous Windows.")
        self._u = ctypes.windll.user32  # type: ignore[attr-defined]

    def _send(self, *inputs: INPUT) -> None:
        arr = (INPUT * len(inputs))(*inputs)
        sent = self._u.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
        if sent != len(inputs):
            raise OSError("Windows a refusé l'entrée (fenêtre au niveau administrateur ? UIPI).")

    def _mouse(self, flags: int, data: int = 0) -> INPUT:
        return INPUT(type=0, mi=MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0))

    def _key(self, vk: int, up: bool, scan: int = 0, unicode: bool = False) -> INPUT:
        flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_UNICODE if unicode else 0)
        if not unicode and vk in EXTENDED:
            flags |= KEYEVENTF_EXTENDEDKEY
        return INPUT(type=1, ki=KEYBDINPUT(0 if unicode else vk, scan, flags, 0, 0))

    def move(self, x: int, y: int) -> None:
        self._u.SetCursorPos(int(x), int(y))

    def click(self, x: int, y: int, button: str = "left", count: int = 1) -> None:
        down, up = MOUSEEVENTF[button]
        self.move(x, y); time.sleep(0.05)
        for i in range(count):
            self._send(self._mouse(down), self._mouse(up))
            if i + 1 < count:
                time.sleep(0.06)

    def type_text(self, text: str) -> None:
        for ch in text.replace("\r\n", "\n"):
            if ch == "\n":
                self.press([0x0D]); continue
            if ch == "\t":
                self.press([0x09]); continue
            for unit in _utf16_units(ch):
                self._send(self._key(0, False, unit, True), self._key(0, True, unit, True))
            time.sleep(0.008)

    def press(self, vks: list[int]) -> None:
        self._send(*[self._key(v, False) for v in vks], *[self._key(v, True) for v in reversed(vks)])

    def scroll(self, x: int, y: int, notches: int) -> None:
        self.move(x, y); time.sleep(0.03)
        self._send(self._mouse(MOUSEEVENTF_WHEEL, notches * 120))

    def cursor_pos(self) -> tuple[int, int]:
        pt = wintypes.POINT()
        self._u.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y


def _utf16_units(ch: str) -> list[int]:
    b = ch.encode("utf-16-le")
    return [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]


def panic_pressed() -> bool:
    """Ctrl+Alt+X maintenu : arrêt d'urgence de l'agent (lecture directe de l'état du clavier)."""
    if not IS_WINDOWS:
        return False
    gs = ctypes.windll.user32.GetAsyncKeyState  # type: ignore[attr-defined]
    return all(gs(k) & 0x8000 for k in (0x11, 0x12, ord("X")))
