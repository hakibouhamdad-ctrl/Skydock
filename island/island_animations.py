"""Dessin des icônes d'état et des glyphes de boutons (QPainter pur, sans ressource externe)."""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap

from ..core.states import AgentState


def _pen(color: QColor, w: float) -> QPen:
    pen = QPen(color, w)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _alpha(c: QColor, a: float) -> QColor:
    out = QColor(c)
    out.setAlphaF(max(0.0, min(1.0, a)))
    return out


# ------------------------------------------------------------------ icônes d'état
def draw_state_icon(p: QPainter, state: AgentState, anim: str, rect: QRectF, t: float,
                    color: QColor, age: float, animate: bool, logo: QPixmap | None = None) -> None:
    """Dessine l'icône de `state` dans `rect`. `t` = temps continu (s), `age` = secondes depuis l'entrée dans l'état."""
    if not animate:
        t, age = 0.0, 10.0
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    s = min(rect.width(), rect.height())
    c = rect.center()
    pen_w = max(1.6, s * 0.11)
    if state is AgentState.IDLE:
        a = 0.85 + (0.15 * math.sin(t * 2.0) if anim == "breathe" else 0.0)
        if logo is not None and not logo.isNull():
            p.setOpacity(a)
            p.drawPixmap(rect.toRect(), logo)
        else:
            p.setBrush(_alpha(color, a)); p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(c, s * 0.18, s * 0.18)
    elif state is AgentState.LISTENING:
        _mic(p, rect, color, pen_w)
        if anim == "pulse":
            for k in range(2):
                ph = (t * 0.9 + k * 0.5) % 1.0
                p.setPen(_pen(_alpha(color, 0.55 * (1 - ph)), pen_w * 0.7))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, s * (0.5 + 0.35 * ph), s * (0.5 + 0.35 * ph))
        elif anim == "bars":
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
            n, bw = 4, s * 0.12
            gap = (s - n * bw) / (n + 1)
            for i in range(n):
                h = s * (0.25 + 0.55 * abs(math.sin(t * 5 + i * 1.2)))
                x = rect.left() + gap + i * (bw + gap)
                p.drawRoundedRect(QRectF(x, c.y() - h / 2, bw, h), bw / 2, bw / 2)
            p.restore(); return
    elif state is AgentState.THINKING:
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
        if anim == "orbit":
            p.setPen(_pen(_alpha(color, 0.25), pen_w * 0.6)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, s * 0.34, s * 0.34)
            ang = t * 4.0
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
            p.drawEllipse(QPointF(c.x() + math.cos(ang) * s * 0.34, c.y() + math.sin(ang) * s * 0.34), s * 0.09, s * 0.09)
        else:
            for i in range(3):
                dy = -math.sin(t * 5 - i * 0.9) * s * 0.14 if anim == "dots" else 0.0
                a = 1.0 if anim == "dots" else 0.8
                p.setBrush(_alpha(color, a))
                p.drawEllipse(QPointF(c.x() + (i - 1) * s * 0.28, c.y() + dy), s * 0.09, s * 0.09)
    elif state is AgentState.WORKING:
        r = QRectF(c.x() - s * 0.34, c.y() - s * 0.34, s * 0.68, s * 0.68)
        if anim == "sweep":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_alpha(color, 0.25)); p.drawRoundedRect(QRectF(rect.left(), c.y() - s * 0.07, s, s * 0.14), s * 0.07, s * 0.07)
            ph = (t * 1.2) % 1.0
            w = s * 0.35
            x = rect.left() + (s - w) * (0.5 - 0.5 * math.cos(ph * 2 * math.pi))
            p.setBrush(color); p.drawRoundedRect(QRectF(x, c.y() - s * 0.07, w, s * 0.14), s * 0.07, s * 0.07)
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(_pen(_alpha(color, 0.25), pen_w)); p.drawEllipse(r)
            p.setPen(_pen(color, pen_w))
            start = int(-t * 360 * 1.1 * 16) if anim == "spinner" else 90 * 16
            p.drawArc(r, start, 100 * 16)
    elif state is AgentState.PAUSED:
        a = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 3.5)) if anim == "blink" else 1.0
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(_alpha(color, a))
        bw, bh = s * 0.2, s * 0.62
        p.drawRoundedRect(QRectF(c.x() - s * 0.24, c.y() - bh / 2, bw, bh), bw * 0.4, bw * 0.4)
        p.drawRoundedRect(QRectF(c.x() + s * 0.04, c.y() - bh / 2, bw, bh), bw * 0.4, bw * 0.4)
    elif state is AgentState.SUCCESS:
        prog = 1.0 if anim == "none" else min(1.0, age / 0.45)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_pen(_alpha(color, 0.9), pen_w)); 
        p.drawArc(QRectF(c.x() - s * 0.4, c.y() - s * 0.4, s * 0.8, s * 0.8), 90 * 16, int(-360 * 16 * min(1.0, prog * 1.6)))
        pts = [QPointF(c.x() - s * 0.2, c.y() + s * 0.02), QPointF(c.x() - s * 0.05, c.y() + s * 0.17), QPointF(c.x() + s * 0.22, c.y() - s * 0.14)]
        path = QPainterPath(pts[0])
        seg = max(0.0, prog * 2 - 0.6)
        first = min(1.0, seg * 2)
        path.lineTo(pts[0] + (pts[1] - pts[0]) * first)
        if seg > 0.5:
            second = min(1.0, (seg - 0.5) * 2)
            path.lineTo(pts[1] + (pts[2] - pts[1]) * second)
        p.setPen(_pen(color, pen_w)); p.drawPath(path)
    elif state is AgentState.ERROR:
        dx = math.sin(age * 45) * s * 0.07 * max(0.0, 1 - age / 0.5) if anim == "shake" else 0.0
        p.translate(dx, 0)
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(_pen(color, pen_w))
        p.drawEllipse(c, s * 0.4, s * 0.4)
        p.drawLine(QPointF(c.x(), c.y() - s * 0.2), QPointF(c.x(), c.y() + s * 0.04))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
        p.drawEllipse(QPointF(c.x(), c.y() + s * 0.17), s * 0.05, s * 0.05)
    p.restore()


def _mic(p: QPainter, rect: QRectF, color: QColor, pen_w: float) -> None:
    s = min(rect.width(), rect.height()); c = rect.center()
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    p.drawRoundedRect(QRectF(c.x() - s * 0.11, c.y() - s * 0.34, s * 0.22, s * 0.44), s * 0.11, s * 0.11)
    p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(_pen(color, pen_w * 0.8))
    p.drawArc(QRectF(c.x() - s * 0.22, c.y() - s * 0.2, s * 0.44, s * 0.4), 200 * 16, 140 * 16)
    p.drawLine(QPointF(c.x(), c.y() + s * 0.2), QPointF(c.x(), c.y() + s * 0.34))


# ------------------------------------------------------------------ glyphes de boutons
def draw_glyph(p: QPainter, kind: str, rect: QRectF, color: QColor) -> None:
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = min(rect.width(), rect.height()); c = rect.center(); w = max(1.6, s * 0.09)
    p.setPen(_pen(color, w)); p.setBrush(Qt.BrushStyle.NoBrush)
    if kind == "mic":
        _mic(p, rect, color, w * 1.2)
    elif kind == "pause":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
        p.drawRoundedRect(QRectF(c.x() - s * 0.22, c.y() - s * 0.26, s * 0.15, s * 0.52), 2, 2)
        p.drawRoundedRect(QRectF(c.x() + s * 0.07, c.y() - s * 0.26, s * 0.15, s * 0.52), 2, 2)
    elif kind == "play":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
        path = QPainterPath(QPointF(c.x() - s * 0.16, c.y() - s * 0.27))
        path.lineTo(c.x() + s * 0.28, c.y()); path.lineTo(c.x() - s * 0.16, c.y() + s * 0.27); path.closeSubpath()
        p.drawPath(path)
    elif kind == "stop":
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
        p.drawRoundedRect(QRectF(c.x() - s * 0.22, c.y() - s * 0.22, s * 0.44, s * 0.44), s * 0.08, s * 0.08)
    elif kind == "send":
        p.drawLine(QPointF(c.x(), c.y() + s * 0.26), QPointF(c.x(), c.y() - s * 0.26))
        p.drawLine(QPointF(c.x(), c.y() - s * 0.26), QPointF(c.x() - s * 0.2, c.y() - s * 0.06))
        p.drawLine(QPointF(c.x(), c.y() - s * 0.26), QPointF(c.x() + s * 0.2, c.y() - s * 0.06))
    elif kind == "gear":
        for i in range(6):
            a = i * math.pi / 3
            p.drawLine(QPointF(c.x() + math.cos(a) * s * 0.3, c.y() + math.sin(a) * s * 0.3),
                       QPointF(c.x() + math.cos(a) * s * 0.42, c.y() + math.sin(a) * s * 0.42))
        p.drawEllipse(c, s * 0.27, s * 0.27); p.drawEllipse(c, s * 0.1, s * 0.1)
    elif kind == "chevron_up":
        p.drawLine(QPointF(c.x() - s * 0.22, c.y() + s * 0.1), QPointF(c.x(), c.y() - s * 0.12))
        p.drawLine(QPointF(c.x(), c.y() - s * 0.12), QPointF(c.x() + s * 0.22, c.y() + s * 0.1))
    p.restore()
