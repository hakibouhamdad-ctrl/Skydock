"""Fenêtre Dynamic Island — noir pur, morphing compact ↔ étendu, indépendante de la fenêtre principale."""
from __future__ import annotations

import logging
import math
import time

from PyQt6.QtCore import (QEasingCurve, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer,
                          QVariantAnimation, pyqtSignal)
from PyQt6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath,
                         QPixmap, QScreen)
from PyQt6.QtWidgets import (QAbstractButton, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QVBoxLayout, QWidget)

from .. import paths
from ..config import IslandConfig
from ..core.states import AgentState
from . import win_utils
from .island_animations import draw_glyph, draw_state_icon
from .island_states import meta

log = logging.getLogger(__name__)

BLACK = QColor(0, 0, 0, 255)       # fond de l'Island : noir pur, jamais modifié par la transparence


def _white(alpha: float) -> QColor:
    c = QColor(255, 255, 255)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


class IconButton(QAbstractButton):
    def __init__(self, kind: str, tooltip: str, danger: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind, self._danger = kind, danger
        self.setToolTip(tooltip)
        self.setFixedSize(30, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_kind(self, kind: str, tooltip: str | None = None) -> None:
        self._kind = kind
        if tooltip:
            self.setToolTip(tooltip)
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        a = 0.28 if self.isDown() else (0.2 if self.underMouse() else 0.1)
        base = QColor(244, 95, 95) if self._danger else QColor(255, 255, 255)
        bg = QColor(base); bg.setAlphaF(a if not self._danger else a * 1.3)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(bg if self.isEnabled() else _white(0.05))
        p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        glyph = QColor(255, 140, 140) if self._danger else QColor(255, 255, 255)
        glyph.setAlphaF(0.95 if self.isEnabled() else 0.28)
        draw_glyph(p, self._kind, QRectF(self.rect()).adjusted(7, 7, -7, -7), glyph)


class ElidedLabel(QLabel):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = ""
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_full_text(self, text: str) -> None:
        self._full = text
        self.setToolTip(text if len(text) > 40 else "")
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        fm = QFontMetrics(self.font())
        p.setFont(self.font()); p.setPen(self.palette().windowText().color())
        p.drawText(self.rect(), int(self.alignment()),
                   fm.elidedText(self._full, Qt.TextElideMode.ElideRight, self.width()))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(10, QFontMetrics(self.font()).height())


class StateIcon(QWidget):
    def __init__(self, island: "DynamicIsland") -> None:
        super().__init__(island)
        self._island = island
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        self._island.paint_icon(p, QRectF(self.rect()))


class ProgressStrip(QWidget):
    def __init__(self, island: "DynamicIsland") -> None:
        super().__init__(island)
        self._island = island
        self._fraction: float | None = None
        self.setFixedHeight(4)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_fraction(self, f: float | None) -> None:
        self._fraction = f
        self.update()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()); rad = r.height() / 2
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(_white(0.12)); p.drawRoundedRect(r, rad, rad)
        col = meta(self._island.display_state).color
        p.setBrush(col)
        if self._fraction is None:
            ph = (time.monotonic() * 0.9) % 1.0
            w = r.width() * 0.3
            x = (r.width() + w) * ph - w
            p.setClipRect(r)
            p.drawRoundedRect(QRectF(x, 0, w, r.height()), rad, rad)
        else:
            p.drawRoundedRect(QRectF(0, 0, r.width() * self._fraction, r.height()), rad, rad)


class DynamicIsland(QWidget):
    submitted = pyqtSignal(str)
    pause_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    mic_clicked = pyqtSignal()
    settings_clicked = pyqtSignal()
    moved = pyqtSignal(int, int)            # offset_x, offset_y
    expanded_changed = pyqtSignal(bool)
    confirmation_answered = pyqtSignal(str, bool)      # id, autorisé

    def __init__(self, cfg: IslandConfig) -> None:
        super().__init__(None)
        self._cfg = cfg.copy().validate()
        self.display_state = AgentState.IDLE
        self._detail = ""
        self._state_since = time.monotonic()
        self._expanded = False
        self._user_visible = True
        self._size_anim: QVariantAnimation | None = None
        self._fade_anim: QPropertyAnimation | None = None
        self._cur_size = QSize(10, 10)
        self._press_global = None
        self._press_win_pos = None
        self._dragging = False
        self._last_interaction = time.monotonic()
        self._progress_visible = False
        self._confirming = False
        self._observing = False
        self._logo = QPixmap(str(paths.asset("logo_white.png")))
        self._hwnd = 0

        self.setObjectName("DynamicIsland")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setWindowTitle("Skydock Dynamic Island")

        self._build_panel()
        self._timer = QTimer(self); self._timer.setInterval(33); self._timer.timeout.connect(self._on_tick)
        self._housekeeping = QTimer(self); self._housekeeping.setInterval(1000)
        self._housekeeping.timeout.connect(self._on_housekeeping); self._housekeeping.start()
        self._topmost_timer = QTimer(self); self._topmost_timer.setInterval(2500)
        self._topmost_timer.timeout.connect(self._reassert_topmost)

        app = QGuiApplication.instance()
        if app is not None:
            app.screenAdded.connect(lambda *_: self._reposition())
            app.screenRemoved.connect(lambda *_: self._reposition())
            for sc in app.screens():
                sc.geometryChanged.connect(lambda *_: self._reposition())

        self._leave_timer = QTimer(self); self._leave_timer.setSingleShot(True); self._leave_timer.setInterval(450)
        self._leave_timer.timeout.connect(self._collapse_if_cursor_gone)
        self._hover_timer = QTimer(self); self._hover_timer.setSingleShot(True); self._hover_timer.setInterval(220)
        self._hover_timer.timeout.connect(self._expand_if_still_hovered)
        self._hover_opened = False       # ouverte au survol : se repliera quand la souris partira
        self._hover_blocked = False      # repliée à la main sous le curseur : ne pas rouvrir aussitôt

        self._apply_fonts_and_styles()
        self._cur_size = self._target_size()
        self._place(self._cur_size)

    # ------------------------------------------------------------------ panel étendu
    def _build_panel(self) -> None:
        self._panel = QWidget(self)
        self._panel.hide()
        self._panel_fx = QGraphicsOpacityEffect(self._panel)
        self._panel.setGraphicsEffect(self._panel_fx)
        root = QVBoxLayout(self._panel); root.setContentsMargins(20, 14, 20, 16); root.setSpacing(8)

        head = QHBoxLayout(); head.setSpacing(10)
        self._icon = StateIcon(self)
        self._icon.setParent(self._panel)
        head.addWidget(self._icon)
        titles = QVBoxLayout(); titles.setSpacing(0)
        self._title = ElidedLabel(); self._subtitle = ElidedLabel()
        titles.addWidget(self._title); titles.addWidget(self._subtitle)
        head.addLayout(titles, 1)
        self._btn_mic = IconButton("mic", "Commande vocale")
        self._btn_pause = IconButton("pause", "Pause")
        self._btn_stop = IconButton("stop", "Arrêter la tâche", danger=True)
        self._btn_gear = IconButton("gear", "Personnalisation de l'Island")
        self._btn_close = IconButton("chevron_up", "Réduire")
        for b in (self._btn_mic, self._btn_pause, self._btn_stop, self._btn_gear, self._btn_close):
            head.addWidget(b)
        root.addLayout(head)

        self._model_label = ElidedLabel()
        root.addWidget(self._model_label)
        self._progress = ProgressStrip(self)
        self._progress.setParent(self._panel)
        root.addWidget(self._progress)
        self._preview = ElidedLabel()
        root.addWidget(self._preview)
        self._obs_label = ElidedLabel(); self._obs_label.hide()
        root.addWidget(self._obs_label)
        root.addStretch(1)

        # --- zone de confirmation (remplace la saisie tant qu'une action sensible attend une réponse)
        self._confirm_box = QWidget(); self._confirm_box.hide()
        cb = QVBoxLayout(self._confirm_box); cb.setContentsMargins(0, 0, 0, 0); cb.setSpacing(6)
        self._confirm_text = QLabel(); self._confirm_text.setWordWrap(True)
        self._confirm_text.setStyleSheet("color: rgb(255,214,140);")
        crow = QHBoxLayout(); crow.setSpacing(8)
        self._btn_allow = QPushButton("Autoriser"); self._btn_deny = QPushButton("Refuser")
        for b, bg in ((self._btn_allow, "rgba(72,207,144,0.30)"), (self._btn_deny, "rgba(244,95,95,0.30)")):
            b.setCursor(Qt.CursorShape.PointingHandCursor); b.setFocusPolicy(Qt.FocusPolicy.NoFocus); b.setFixedHeight(30)
            b.setStyleSheet(f"QPushButton{{background:{bg};color:white;border:none;border-radius:15px;padding:0 18px;}}"
                            "QPushButton:hover{background:rgba(255,255,255,0.28);}")
        crow.addWidget(self._btn_allow); crow.addWidget(self._btn_deny); crow.addStretch(1)
        cb.addWidget(self._confirm_text); cb.addLayout(crow)
        root.addWidget(self._confirm_box)
        self._confirm_id = ""
        self._btn_allow.clicked.connect(lambda: self._answer(True))
        self._btn_deny.clicked.connect(lambda: self._answer(False))

        row = QHBoxLayout(); row.setSpacing(8)
        self._input = QLineEdit()
        self._input.setPlaceholderText("Donnez une instruction à Skydock…")
        self._input.setClearButtonEnabled(False)
        self._btn_send = IconButton("send", "Envoyer")
        row.addWidget(self._input, 1); row.addWidget(self._btn_send)
        self._input_row = QWidget(); self._input_row.setLayout(row); row.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self._input_row)

        self._btn_mic.clicked.connect(self.mic_clicked)
        self._btn_pause.clicked.connect(self.pause_clicked)
        self._btn_stop.clicked.connect(self.stop_clicked)
        self._btn_gear.clicked.connect(self.settings_clicked)
        self._btn_close.clicked.connect(self.collapse)
        self._btn_send.clicked.connect(self._submit)
        self._input.returnPressed.connect(self._submit)
        self._input.textEdited.connect(lambda _t: self._touch())
        self.set_controls(can_pause=False, paused=False, can_stop=False, mic_available=False)

    def _apply_fonts_and_styles(self) -> None:
        c = self._cfg
        base = QFont(); base.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "Arial"])
        base.setPointSizeF(c.font_size); base.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self.setFont(base)
        bold = QFont(base); bold.setBold(True); bold.setPointSizeF(c.font_size * 1.15)
        small = QFont(base); small.setPointSizeF(max(7.0, c.font_size * 0.88))
        sec = c.secondary_opacity / 100.0
        def style(label: ElidedLabel, font: QFont, alpha: float) -> None:
            label.setFont(font)
            pal = label.palette(); pal.setColor(pal.ColorRole.WindowText, _white(alpha)); label.setPalette(pal)
        style(self._title, bold, 1.0); style(self._subtitle, small, sec)
        style(self._model_label, small, sec); style(self._preview, small, sec)
        style(self._obs_label, small, 0.95)
        pal = self._obs_label.palette(); pal.setColor(pal.ColorRole.WindowText, QColor(120, 190, 255)); self._obs_label.setPalette(pal)
        self._confirm_text.setFont(small)
        self._input.setFont(base)
        self._input.setStyleSheet(
            "QLineEdit{background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.10);"
            "border-radius:15px;padding:6px 14px;color:white;selection-background-color:rgba(255,255,255,0.28);}"
            "QLineEdit:focus{border:1px solid rgba(255,255,255,0.28);background:rgba(255,255,255,0.11);}")
        self._input.setFixedHeight(32)
        self._icon.setFixedSize(int(c.icon_size * 1.5), int(c.icon_size * 1.5))
        self._model_label.setVisible(c.show_model)
        self._progress.setVisible(c.show_progress and self._progress_visible)
        self._preview.setVisible(c.show_preview)
        self._btn_gear.setVisible(c.show_quick_settings)

    # ------------------------------------------------------------------ API publique
    @property
    def config(self) -> IslandConfig:
        return self._cfg

    @property
    def is_expanded(self) -> bool:
        return self._expanded

    def apply_config(self, cfg: IslandConfig) -> None:
        self._cfg = cfg.copy().validate()
        self._apply_fonts_and_styles()
        self._refresh_texts()
        self._morph_to(self._target_size(), grow=self._expanded)
        self._sync_timer(); self._update_visibility(); self.update()

    def set_display_state(self, state: AgentState, detail: str = "") -> None:
        changed = state is not self.display_state
        self.display_state, self._detail = state, detail
        if changed:
            self._state_since = time.monotonic()
        self._refresh_texts()
        self._morph_to(self._target_size(), grow=self._expanded or self._cur_size.width() < self._target_size().width())
        self._sync_timer(); self._update_visibility(); self.update(); self._icon.update()

    def set_model(self, label: str) -> None:
        self._model = label
        self._refresh_texts()

    def set_progress(self, fraction: float | None, visible: bool = True) -> None:
        self._progress_visible = visible
        self._progress.set_fraction(fraction)
        self._progress.setVisible(self._cfg.show_progress and visible)
        self._sync_timer()

    def set_preview(self, text: str) -> None:
        self._preview_text = text
        self._refresh_texts()

    def set_controls(self, *, can_pause: bool, paused: bool, can_stop: bool, mic_available: bool) -> None:
        self._btn_pause.setEnabled(can_pause)
        self._btn_pause.set_kind("play" if paused else "pause", "Reprendre" if paused else "Pause")
        self._btn_stop.setEnabled(can_stop)
        self._btn_mic.setEnabled(mic_available)
        self._btn_mic.setToolTip("Commande vocale (cliquer à nouveau pour interrompre)" if mic_available
                                 else "Commande vocale indisponible (voir Paramètres › Voix)")

    def set_user_visible(self, visible: bool) -> None:
        self._user_visible = visible
        self._update_visibility()

    @property
    def user_visible(self) -> bool:
        return self._user_visible

    def show_confirmation(self, cid: str, text: str) -> None:
        self._confirm_id, self._confirming = cid, True
        self._confirm_text.setText("⚠  " + text[:300])
        self._confirm_box.show(); self._input_row.hide()
        self._update_visibility()
        self.expand(focus=False)

    def hide_confirmation(self) -> None:
        self._confirming = False; self._confirm_id = ""
        self._confirm_box.hide(); self._input_row.show()
        self._update_visibility()

    def _answer(self, allowed: bool) -> None:
        cid = self._confirm_id
        self.hide_confirmation()
        if cid:
            self.confirmation_answered.emit(cid, allowed)

    def set_observing(self, observing: bool, text: str = "Skydock observe votre écran") -> None:
        self._observing = observing
        self._obs_label.set_full_text("●  " + text if observing else "")
        self._obs_label.setVisible(observing)
        self._sync_timer(); self.update()

    def expand(self, focus: bool = True) -> None:
        if self._expanded:
            if focus:
                self.focus_input()
            return
        self._expanded = True
        self._touch()
        self._update_visibility()
        if self._hwnd:
            win_utils.set_no_activate(self._hwnd, False)
        self._morph_to(self._target_size(), grow=True)
        self.expanded_changed.emit(True)
        if focus:
            QTimer.singleShot(self._cfg_ms(300), self.focus_input)

    def collapse(self) -> None:
        if not self._expanded:
            return
        self._expanded = False
        self._hover_opened = False
        self._hover_timer.stop()
        self._hover_blocked = self.isVisible() and self.geometry().contains(QCursor.pos())
        self._panel.hide()
        self._input.clearFocus()
        if self._hwnd:
            win_utils.set_no_activate(self._hwnd, True)
        self._morph_to(self._target_size(), grow=False)
        self.expanded_changed.emit(False)
        self._update_visibility()

    def toggle_expanded(self) -> None:
        self.collapse() if self._expanded else self.expand()

    def focus_input(self) -> None:
        if self._expanded and self.isVisible():
            self.activateWindow(); self.raise_(); self._input.setFocus()

    def pill_rect(self) -> QRect:
        return self.geometry()

    # ------------------------------------------------------------------ textes
    _model = ""
    _preview_text = ""
    _moved = False
    _hide_after_fade = False
    _fade_target = 1.0

    def _compact_text(self) -> str:
        if self.display_state is AgentState.IDLE:
            return ""
        if not self._cfg.state_styles[meta(self.display_state).key]["show_text"]:
            return ""
        return self._detail if self._detail and len(self._detail) <= 60 else meta(self.display_state).label

    def _refresh_texts(self) -> None:
        m = meta(self.display_state)
        self._title.set_full_text(m.label)
        self._subtitle.set_full_text(self._detail or ("Skydock est prêt." if self.display_state is AgentState.IDLE else ""))
        self._model_label.set_full_text(f"Modèle : {self._model}" if self._model else "Modèle : aucun configuré")
        self._preview.set_full_text(self._preview_text or "Aucune action récente.")

    # ------------------------------------------------------------------ géométrie
    def _cfg_ms(self, ms: int) -> int:
        return ms if self._cfg.animations_enabled else 1

    def _compact_size(self) -> QSize:
        c = self._cfg
        text = self._compact_text()
        w = c.compact_width
        if text:
            fm = QFontMetrics(self.font())
            need = int(c.compact_height * 0.5 + c.icon_size + 10 + fm.horizontalAdvance(text) + c.compact_height * 0.5)
            w = max(w, min(need, c.expanded_width - 40))
        return QSize(w, c.compact_height)

    def _target_size(self) -> QSize:
        return QSize(self._cfg.expanded_width, self._cfg.expanded_height) if self._expanded else self._compact_size()

    def _screen(self) -> QScreen | None:
        screens = QGuiApplication.screens()
        if not screens:
            return QGuiApplication.primaryScreen()
        return screens[max(0, min(self._cfg.monitor_index, len(screens) - 1))]

    def _origin_for(self, size: QSize) -> tuple[int, int]:
        sc = self._screen()
        if sc is None:
            return 0, 0
        g = sc.geometry()
        x = g.x() + g.width() // 2 + self._cfg.offset_x - size.width() // 2
        y = g.y() + (0 if self._cfg.notch_mode else self._cfg.offset_y)
        x = max(g.left(), min(x, g.right() - size.width() + 1))
        y = max(g.top(), min(y, g.bottom() - size.height() + 1))
        return x, y

    def _place(self, size: QSize) -> None:
        self._cur_size = size
        x, y = self._origin_for(size)
        self.setGeometry(x, y, size.width(), size.height())
        ew, eh = self._cfg.expanded_width, self._cfg.expanded_height
        self._panel.setGeometry((size.width() - ew) // 2, 0, ew, eh)

    def _reposition(self) -> None:
        try:
            if self._size_anim is None:
                self._place(self._cur_size)
        except RuntimeError:        # fenêtre déjà détruite (signal d'écran tardif)
            pass

    def _morph_to(self, target: QSize, grow: bool) -> None:
        if self._size_anim is not None:
            self._size_anim.stop(); self._size_anim = None
        if not self._cfg.animations_enabled or not self.isVisible() or target == self._cur_size:
            self._place(target); self._after_morph(); return
        anim = QVariantAnimation(self)
        anim.setStartValue(self._cur_size); anim.setEndValue(target)
        anim.setDuration(340 if grow else 260)
        curve = QEasingCurve(QEasingCurve.Type.OutBack if grow else QEasingCurve.Type.OutCubic)
        if grow:
            curve.setOvershoot(0.8)
        anim.setEasingCurve(curve)
        anim.valueChanged.connect(lambda v: self._place(QSize(max(8, v.width()), max(8, v.height()))))
        anim.finished.connect(self._on_morph_finished)
        self._size_anim = anim
        anim.start()

    def _on_morph_finished(self) -> None:
        self._size_anim = None
        self._place(self._target_size())
        self._after_morph()

    def _after_morph(self) -> None:
        if self._expanded and not self._panel.isVisible():
            self._panel_fx.setOpacity(0.0 if self._cfg.animations_enabled else 1.0)
            self._panel.show()
            if self._cfg.animations_enabled:
                a = QPropertyAnimation(self._panel_fx, b"opacity", self)
                a.setDuration(160); a.setStartValue(0.0); a.setEndValue(1.0); a.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self.update()

    # ------------------------------------------------------------------ visibilité
    def _should_show(self) -> bool:
        if self._confirming:
            return True                       # une demande de confirmation doit toujours être vue
        if not self._user_visible:
            return False
        return (self._cfg.always_visible or self.display_state is not AgentState.IDLE or self._expanded)

    def _update_visibility(self) -> None:
        want = self._should_show()
        if want and not self.isVisible():
            self._place(self._target_size())
            self.setWindowOpacity(0.0 if self._cfg.animations_enabled else 1.0)
            self._fade_target = 1.0 if not self._cfg.animations_enabled else 0.0
            self.show()
            self._init_hwnd()
            self._topmost_timer.start()
            self._fade(1.0)
            self._sync_timer()
        elif want and self._fade_target != 1.0:
            self._topmost_timer.start()          # masquage interrompu (ex. masquer puis réafficher aussitôt)
            self._fade(1.0)
            self._sync_timer()
        elif not want and self.isVisible() and self._fade_target != 0.0:
            self._topmost_timer.stop(); self._timer.stop()
            if self._cfg.animations_enabled:
                self._fade(0.0, then_hide=True)
            else:
                self._fade_target = 0.0
                self.hide()

    def _fade(self, to: float, then_hide: bool = False) -> None:
        """Fondu d'apparition/disparition : une seule animation persistante, réutilisée (jamais détruite en cours de route)."""
        if self._fade_anim is None:
            self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
            self._fade_anim.finished.connect(self._on_fade_finished)
        self._fade_anim.stop()
        self._fade_target = to
        self._hide_after_fade = then_hide
        self._fade_anim.setDuration(self._cfg_ms(200))
        self._fade_anim.setStartValue(self.windowOpacity()); self._fade_anim.setEndValue(to)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        if self._hide_after_fade and not self._should_show():
            self.hide()
        elif self._fade_target == 1.0 and self.windowOpacity() < 1.0:
            self.setWindowOpacity(1.0)           # garantit qu'une Island visible n'est jamais restée transparente
        self._hide_after_fade = False

    def _init_hwnd(self) -> None:
        try:
            self._hwnd = int(self.winId())
            win_utils.hide_from_taskbar(self._hwnd)
            win_utils.set_no_activate(self._hwnd, not self._expanded)
            win_utils.keep_topmost(self._hwnd)
        except Exception:
            log.exception("initialisation Win32 de l'Island échouée")

    def _reassert_topmost(self) -> None:
        if self._hwnd and self.isVisible():
            win_utils.keep_topmost(self._hwnd)

    # ------------------------------------------------------------------ animation
    def _anim_name(self) -> str:
        return self._cfg.state_styles[meta(self.display_state).key]["animation"]

    def _sync_timer(self) -> None:
        need = self.isVisible() and self._cfg.animations_enabled and (
            self._anim_name() != "none"
            or self._observing
            or (self._expanded and self._progress.isVisible() and self._progress._fraction is None))
        if need and not self._timer.isActive():
            self._timer.start()
        elif not need and self._timer.isActive():
            self._timer.stop()

    def _on_tick(self) -> None:
        self.update()
        if self._panel.isVisible():
            self._icon.update(); self._progress.update()

    def paint_icon(self, p: QPainter, rect: QRectF) -> None:
        draw_state_icon(p, self.display_state, self._anim_name(), rect, time.monotonic(),
                        meta(self.display_state).color, time.monotonic() - self._state_since,
                        self._cfg.animations_enabled, self._logo)

    # ------------------------------------------------------------------ rendu
    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = self._cfg
        t = 0.0
        if c.expanded_height > c.compact_height:
            t = max(0.0, min(1.0, (h - c.compact_height) / (c.expanded_height - c.compact_height)))
        pct = c.corner_radius / 100.0
        r_c = c.compact_height / 2 * pct
        r_e = min(36.0, c.expanded_height / 2) * pct
        radius = min(r_c + (r_e - r_c) * t, min(w, h) / 2)
        path = self._notch_path(w, h, radius) if c.notch_mode else QPainterPath()
        if not c.notch_mode:
            path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
        p.setPen(Qt.PenStyle.NoPen)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillPath(path, BLACK)                         # noir pur, opaque
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if not self._expanded:
            self._paint_compact(p, w, h)
            if self._observing:
                pulse = 0.55 + 0.45 * math.sin(time.monotonic() * 4) if c.animations_enabled else 1.0
                col = QColor(120, 190, 255); col.setAlphaF(pulse)
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(col)
                p.drawEllipse(QRectF(w - h * 0.5 - 3, h / 2 - 3, 6, 6))

    @staticmethod
    def _notch_path(w: int, h: int, radius: float) -> QPainterPath:
        """Encoche : bord supérieur plat collé à l'écran, évasements concaves en haut, coins arrondis en bas."""
        ear = min(12.0, h / 3)
        r = max(0.0, min(radius, h - ear, w / 2 - ear))
        path = QPainterPath()
        path.moveTo(0, 0); path.lineTo(w, 0); path.quadTo(w - ear, 0, w - ear, ear)
        path.lineTo(w - ear, h - r); path.quadTo(w - ear, h, w - ear - r, h)
        path.lineTo(ear + r, h); path.quadTo(ear, h, ear, h - r)
        path.lineTo(ear, ear); path.quadTo(ear, 0, 0, 0); path.closeSubpath()
        return path

    def _collapse_if_cursor_gone(self) -> None:
        """Replie l'Island quand la souris est partie — sauf si une saisie ou une confirmation est en cours."""
        if (not self._expanded or not (self._cfg.collapse_on_leave or self._hover_opened) or self._confirming or self._dragging
                or self._input.text().strip() or self.geometry().contains(QCursor.pos())):
            return
        self.collapse()

    def _expand_if_still_hovered(self) -> None:
        if (self._expanded or not self._cfg.expand_on_hover or self._hover_blocked or self._press_global is not None
                or not self.isVisible() or not self.geometry().contains(QCursor.pos())):
            return
        self.expand(focus=False)          # le survol ne vole jamais le focus de l'application en cours
        self._hover_opened = True

    def set_input_text(self, text: str) -> None:
        """Texte dicté : affiché pour relecture, envoyé avec Entrée."""
        self.expand(focus=True)
        self._input.setText(text)
        self._touch()

    def _paint_compact(self, p: QPainter, w: int, h: int) -> None:
        c = self._cfg
        text = self._compact_text()
        isz = c.icon_size
        pad = h * 0.5
        gap = 10
        fm = QFontMetrics(self.font())
        tw = fm.horizontalAdvance(text) if text else 0
        avail = w - pad - isz - gap - h * 0.45
        if text and tw > avail:
            text = fm.elidedText(text, Qt.TextElideMode.ElideRight, int(max(10, avail))); tw = fm.horizontalAdvance(text)
        group = isz + (gap + tw if text else 0)
        if c.layout == "centered" or not text:
            x0 = (w - group) / 2
        elif c.layout == "icon_right":
            x0 = pad * 0.9
        else:
            x0 = pad * 0.9
        cy = h / 2
        if c.layout == "icon_right" and text:
            tx, ix = x0, w - pad * 0.9 - isz
        else:
            ix, tx = x0, x0 + isz + gap
        p.save(); p.translate(ix, cy - isz / 2)
        self.paint_icon(p, QRectF(0, 0, isz, isz)); p.restore()
        if text:
            p.setFont(self.font()); p.setPen(_white(0.95))
            p.drawText(QRectF(tx, 0, tw + 4, h), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)

    # ------------------------------------------------------------------ interactions
    def _touch(self) -> None:
        self._last_interaction = time.monotonic()

    def _submit(self) -> None:
        text = self._input.text().strip()
        if text:
            self._input.clear()
            self.submitted.emit(text)

    def _on_housekeeping(self) -> None:
        if (self._expanded and self._cfg.auto_collapse and not self.underMouse()
                and not self._input.text() and time.monotonic() - self._last_interaction > self._cfg.auto_collapse_seconds):
            self.collapse()

    def enterEvent(self, e) -> None:  # noqa: N802
        self._leave_timer.stop(); self._touch()
        if not self._expanded and self._cfg.expand_on_hover and not self._hover_blocked:
            self._hover_timer.start()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self._touch()
        self._hover_timer.stop(); self._hover_blocked = False
        if self._expanded and (self._cfg.collapse_on_leave or self._hover_opened):
            self._leave_timer.start()
        super().leaveEvent(e)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self._touch()
        self._hover_timer.stop()
        if e.button() == Qt.MouseButton.LeftButton:
            self._press_global = e.globalPosition().toPoint()
            self._press_win_pos = self.pos()
            self._dragging = False
            self._moved = False

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._press_global is None:
            return
        delta = e.globalPosition().toPoint() - self._press_global
        if delta.manhattanLength() > 5:
            self._moved = True                      # un geste qui bouge n'est jamais un clic
        if not self._cfg.draggable:
            return
        if not self._dragging and delta.manhattanLength() > 5:
            self._dragging = True
            if self._size_anim is not None:
                self._size_anim.stop(); self._size_anim = None
        if self._dragging:
            target = self._press_win_pos + delta
            if self._cfg.notch_mode:
                target.setY(self._press_win_pos.y())          # l'encoche reste collée en haut
            self.move(target)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        was_drag, self._press_global = self._dragging, None
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if was_drag:
            self._dragging = False
            sc = self._screen()
            if sc is not None:
                g = sc.geometry()
                cx = self.x() + self.width() // 2
                self._cfg.offset_x = cx - (g.x() + g.width() // 2)
                if not self._cfg.notch_mode:
                    self._cfg.offset_y = max(0, self.y() - g.y())
                self._cfg.anchor = "custom"
                self.moved.emit(self._cfg.offset_x, self._cfg.offset_y)
        elif not self._moved and not self._expanded and self._cfg.expand_on_click:
            self.expand()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() == Qt.Key.Key_Escape:
            self.collapse()
        else:
            super().keyPressEvent(e)
