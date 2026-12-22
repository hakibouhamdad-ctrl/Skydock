from __future__ import annotations

import html

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QLabel, QLineEdit, QTextBrowser, QVBoxLayout, QWidget, QHBoxLayout

from ..core.orchestrator import Orchestrator
from ..core.states import AgentState
from .components.widgets import Card, StatusPill, button, h2, hbox, muted, page_container


class AssistantPage(QWidget):
    def __init__(self, orch: Orchestrator) -> None:
        super().__init__()
        self.orch, self.engine = orch, orch.engine
        self._shot_task = ""
        self._shot_idx = 0
        page, v = page_container("Assistant", "Donnez une instruction : Skydock observe l'écran, agit, puis vérifie.")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(page)
        body = QHBoxLayout(); body.setSpacing(14)
        left = QVBoxLayout(); left.setSpacing(10)
        self.view = QTextBrowser(); self.view.setOpenLinks(False); left.addWidget(self.view, 1)
        self.confirm_card = Card(); self.confirm_card.hide()
        self.confirm_text = QLabel(); self.confirm_text.setWordWrap(True); self.confirm_text.setStyleSheet("color:#ffd68c;")
        self.btn_allow = button("Autoriser", primary=True); self.btn_deny = button("Refuser", danger=True)
        self.confirm_card.lay.addWidget(self.confirm_text); self.confirm_card.lay.addLayout(hbox(self.btn_allow, self.btn_deny, stretch_end=True))
        left.addWidget(self.confirm_card)
        self.input = QLineEdit(); self.input.setPlaceholderText("Écrivez une instruction (ex. : ouvre le Bloc-notes et écris une liste de courses)…")
        self.btn_send = button("Envoyer", primary=True); self.btn_mic = button("🎤"); self.btn_mic.setToolTip("Dicter une instruction")
        left.addLayout(hbox(self.input, self.btn_mic, self.btn_send))
        self.btn_pause = button("Pause"); self.btn_stop = button("Arrêter", danger=True)
        self.btn_analyze = button("Analyser l'écran"); self.btn_new = button("Nouvelle conversation")
        self.state_pill = StatusPill("Prêt", "idle"); self.obs = muted("")
        left.addLayout(hbox(self.state_pill, self.btn_pause, self.btn_stop, stretch_end=True))
        left.addLayout(hbox(self.btn_analyze, self.btn_new, self.obs, stretch_end=True))
        body.addLayout(left, 3)
        right = Card(); right.lay.addWidget(h2("Captures utilisées par l'agent"))
        self.shot = QLabel("Aucune capture pour le moment."); self.shot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.shot.setMinimumSize(320, 200); self.shot.setStyleSheet("background:#000;border-radius:10px;color:#777;")
        right.lay.addWidget(self.shot, 1); self.caption = muted("")
        self.btn_prev, self.btn_next = button("◀"), button("▶")
        right.lay.addWidget(self.caption); right.lay.addLayout(hbox(self.btn_prev, self.btn_next, stretch_end=True))
        body.addWidget(right, 2)
        v.addLayout(body, 1)

        self.btn_send.clicked.connect(self._send); self.input.returnPressed.connect(self._send)
        self.btn_mic.clicked.connect(orch.voice.toggle)
        self.btn_pause.clicked.connect(self.engine.toggle_pause); self.btn_stop.clicked.connect(self._stop)
        self.btn_analyze.clicked.connect(lambda: self.analyze())
        self.btn_new.clicked.connect(self._new_conv)
        self.btn_allow.clicked.connect(lambda: self._answer(True)); self.btn_deny.clicked.connect(lambda: self._answer(False))
        self.btn_prev.clicked.connect(lambda: self._step(-1)); self.btn_next.clicked.connect(lambda: self._step(1))
        orch.conversation_changed.connect(self.reload); orch.screenshot_added.connect(self._on_shot)
        orch.analysis_done.connect(self._on_analysis); orch.observing_changed.connect(self._on_observing)
        self.engine.state_changed.connect(lambda *_: self._sync()); self.engine.task_changed.connect(lambda *_: self._sync())
        self.engine.confirmation_requested.connect(self._on_confirm)
        self.engine.confirmation_resolved.connect(lambda _c: self.confirm_card.hide())
        orch.voice.listening_changed.connect(lambda _v: self._sync())
        self.reload(); self._sync()
        pc = self.engine.pending_confirmation
        if pc:
            self._on_confirm(*pc)
        if orch.screens:
            self._shot_task = next(reversed(orch.screens)); self._shot_idx = len(orch.screens[self._shot_task]) - 1; self._show_shot()

    # ------------------------------------------------------------------ conversation
    def reload(self) -> None:
        cm = self.orch.conversations
        parts = []
        for m in (cm.messages(cm.current_id) if cm.current_id else []):
            who, color = ("Vous", "#5aa9ff") if m.role == "user" else ("Skydock", "#48cf90")
            parts.append(f'<p><b style="color:{color}">{who}</b><br>{html.escape(m.text).replace(chr(10), "<br>")}</p>')
        self.view.setHtml("".join(parts) or "<p style='color:#888'>Aucun message. Écrivez une instruction ci-dessous.</p>")
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def _send(self) -> None:
        t = self.input.text().strip()
        if t:
            self.input.clear(); self.orch.submit(t)

    def _new_conv(self) -> None:
        self.orch.conversations.new_conversation(); self.reload()

    def _stop(self) -> None:
        self.engine.stop(); self.orch.voice.stop()

    def analyze(self, question: str = "") -> None:
        self.orch.conversations.add("user", "🔍 Analyse de l'écran" + (f" : {question}" if question else "")); self.reload()
        self.orch.analyze_screen(question)

    def _on_analysis(self, text: str, ok: bool) -> None:
        self.orch.conversations.add("assistant", text if ok else "⚠ " + text); self.reload()

    # ------------------------------------------------------------------ confirmations
    def _on_confirm(self, cid: str, text: str) -> None:
        self._cid = cid; self.confirm_text.setText("⚠  Confirmation requise : " + text); self.confirm_card.show()

    def _answer(self, ok: bool) -> None:
        cid = getattr(self, "_cid", "")
        self.confirm_card.hide()
        if cid:
            self.engine.answer_confirmation(cid, ok)

    # ------------------------------------------------------------------ captures
    def _on_shot(self, task_id: str, caption: str) -> None:
        if task_id != self._shot_task:
            self._shot_task = task_id
        self._shot_idx = len(self.orch.screens.get(task_id, [])) - 1; self._show_shot()

    def _step(self, d: int) -> None:
        n = len(self.orch.screens.get(self._shot_task, []))
        if n:
            self._shot_idx = max(0, min(n - 1, self._shot_idx + d)); self._show_shot()

    def _show_shot(self) -> None:
        lst = self.orch.screens.get(self._shot_task, [])
        if not lst:
            return
        cap, png = lst[self._shot_idx]
        pm = QPixmap(); pm.loadFromData(png)
        self.shot.setPixmap(pm.scaled(self.shot.width() - 4, max(200, self.shot.height() - 4), Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))
        self.caption.setText(f"{cap}  ({self._shot_idx + 1}/{len(lst)})")

    def _on_observing(self, v: bool) -> None:
        self.obs.setText("● Skydock observe votre écran" if v else ""); self.obs.setStyleSheet("color:#78beff;" if v else "")

    # ------------------------------------------------------------------ état
    def _sync(self) -> None:
        busy, st = self.engine.busy, self.engine.state
        paused = st is AgentState.PAUSED
        self.btn_pause.setEnabled(busy); self.btn_pause.setText("Reprendre" if paused else "Pause")
        self.btn_stop.setEnabled(busy or self.orch.voice.listening)
        self.btn_send.setEnabled(not busy)
        ok, why = self.orch.voice.availability()
        self.btn_mic.setEnabled(ok and not busy); self.btn_mic.setToolTip("Dicter (cliquer pour interrompre)" if ok else why)
        self.btn_analyze.setEnabled(not busy)
        kinds = {AgentState.PAUSED: "warn", AgentState.ERROR: "err", AgentState.SUCCESS: "ok", AgentState.IDLE: "idle"}
        from ..island.island_states import STATE_META
        self.state_pill.set(STATE_META[st].label, kinds.get(st, "info"))
