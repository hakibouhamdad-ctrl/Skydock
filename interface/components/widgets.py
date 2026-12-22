from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .styles import ERR, OK, WARN, ACCENT

PILL_COLORS = {"ok": OK, "warn": WARN, "err": ERR, "info": ACCENT, "idle": "#9aa0ab"}


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(18, 16, 18, 16); self.lay.setSpacing(10)


def h1(text: str) -> QLabel:
    l = QLabel(text); l.setObjectName("h1"); return l


def h2(text: str) -> QLabel:
    l = QLabel(text); l.setObjectName("h2"); return l


def muted(text: str, wrap: bool = True) -> QLabel:
    l = QLabel(text); l.setObjectName("muted"); l.setWordWrap(wrap); return l


def button(text: str, *, primary: bool = False, danger: bool = False) -> QPushButton:
    b = QPushButton(text); b.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        b.setProperty("primary", True)
    if danger:
        b.setProperty("danger", True)
    return b


class StatusPill(QLabel):
    def __init__(self, text: str = "", kind: str = "idle") -> None:
        super().__init__()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.set(text, kind)

    def set(self, text: str, kind: str) -> None:
        c = PILL_COLORS.get(kind, PILL_COLORS["idle"])
        self.setText(text)
        self.adjustSize()
        self.setStyleSheet(f"background: rgba(255,255,255,0.06); color: {c}; border: 1px solid {c}55; "
                           "border-radius: 11px; padding: 3px 12px; font-weight: 600;")


def hbox(*widgets, stretch_end: bool = False, spacing: int = 8) -> QHBoxLayout:
    l = QHBoxLayout(); l.setSpacing(spacing); l.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        l.addWidget(w) if isinstance(w, QWidget) else l.addLayout(w)
    if stretch_end:
        l.addStretch(1)
    return l


def page_container(title: str, subtitle: str = "") -> tuple[QWidget, QVBoxLayout]:
    w = QWidget(); w.setObjectName("page")
    v = QVBoxLayout(w); v.setContentsMargins(28, 24, 28, 20); v.setSpacing(14)
    v.addWidget(h1(title))
    if subtitle:
        v.addWidget(muted(subtitle))
    return w, v
