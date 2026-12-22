from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QListWidget, QListWidgetItem, QMessageBox, QTabWidget, QTextBrowser, QVBoxLayout, QWidget
import html

from ..core.orchestrator import Orchestrator
from .components.widgets import button, hbox, page_container
from .tasks import TasksPage


class HistoryPage(QWidget):
    def __init__(self, orch: Orchestrator) -> None:
        super().__init__()
        self.orch = orch
        page, v = page_container("Historique", "Anciennes conversations et activités réalisées — stockées uniquement sur ce PC.")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(page)
        tabs = QTabWidget(); v.addWidget(tabs, 1)
        conv = QWidget(); cl = QVBoxLayout(conv)
        self.list = QListWidget(); self.view = QTextBrowser()
        from PyQt6.QtWidgets import QHBoxLayout
        row = QHBoxLayout(); row.addWidget(self.list, 1); row.addWidget(self.view, 2); cl.addLayout(row, 1)
        self.btn_del, self.btn_all = button("Supprimer cette conversation", danger=True), button("Tout supprimer", danger=True)
        self.btn_open = button("Reprendre cette conversation")
        cl.addLayout(hbox(self.btn_open, self.btn_del, self.btn_all, stretch_end=True))
        tabs.addTab(conv, "Conversations")
        self.activities = TasksPage(orch, read_only=True); tabs.addTab(self.activities, "Activités")
        self.list.currentRowChanged.connect(self._show)
        self.btn_del.clicked.connect(self._delete); self.btn_all.clicked.connect(self._delete_all); self.btn_open.clicked.connect(self._open)
        orch.conversation_changed.connect(self.refresh)
        self._ids: list[int] = []
        self.refresh()

    def refresh(self) -> None:
        convs = self.orch.conversations.conversations()
        self._ids = [c.id for c in convs]
        self.list.clear()
        for c in convs:
            self.list.addItem(QListWidgetItem(f"{c.title or 'Sans titre'}\n{datetime.fromtimestamp(c.updated_at):%d/%m/%Y %H:%M}"))
        if convs:
            self.list.setCurrentRow(0)
        else:
            self.view.setHtml("<p style='color:#888'>Aucune conversation enregistrée.</p>")

    def _show(self, row: int) -> None:
        if not 0 <= row < len(self._ids):
            return
        out = []
        for m in self.orch.conversations.messages(self._ids[row]):
            who = "Vous" if m.role == "user" else "Skydock"
            out.append(f"<p><b>{who}</b> <span style='color:#888'>{datetime.fromtimestamp(m.ts):%H:%M}</span><br>{html.escape(m.text).replace(chr(10), '<br>')}</p>")
        self.view.setHtml("".join(out))
        self.btn_del.setEnabled(True); self.btn_open.setEnabled(True)

    def _open(self) -> None:
        r = self.list.currentRow()
        if 0 <= r < len(self._ids):
            self.orch.conversations.current_id = self._ids[r]; self.orch.conversation_changed.emit()

    def _delete(self) -> None:
        r = self.list.currentRow()
        if 0 <= r < len(self._ids):
            self.orch.conversations.delete(self._ids[r]); self.refresh(); self.orch.conversation_changed.emit()

    def _delete_all(self) -> None:
        if QMessageBox.question(self, "Skydock", "Supprimer toutes les conversations ?") == QMessageBox.StandardButton.Yes:
            self.orch.conversations.clear_all(); self.refresh(); self.orch.conversation_changed.emit()
