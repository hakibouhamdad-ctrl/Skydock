from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QHeaderView, QPlainTextEdit, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from ..core.orchestrator import Orchestrator
from ..core.states import TaskStatus
from .components.widgets import button, hbox, muted, page_container
from .dashboard import STATUS_FR

FILTERS = [("Toutes", None), ("En cours", {TaskStatus.RUNNING, TaskStatus.PAUSED}), ("En attente", {TaskStatus.PENDING}),
           ("Terminées", {TaskStatus.DONE}), ("Interrompues / échouées", {TaskStatus.CANCELLED, TaskStatus.FAILED})]


def describe_task(t) -> str:
    lines = [f"Instruction : {t.instruction}", f"État : {STATUS_FR[t.status.value]}"
             + ("  (résultat vérifié ✓)" if t.verified else "  (résultat non vérifié)" if t.status is TaskStatus.DONE else "")]
    if t.actions:
        lines += ["", "Actions réalisées :"] + [f"  {i + 1}. {a}" for i, a in enumerate(t.actions)]
    if t.errors:
        lines += ["", "Erreurs :"] + [f"  • {e}" for e in t.errors]
    if t.result:
        lines += ["", "Résultat :", t.result]
    return "\n".join(lines)


class TasksPage(QWidget):
    def __init__(self, orch: Orchestrator, read_only: bool = False) -> None:
        super().__init__()
        self.orch, self.engine = orch, orch.engine
        page, v = page_container("Tâches" if not read_only else "Activités", "Chaque tâche garde ses actions, ses erreurs et son résultat.")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(page)
        self.filter = QComboBox()
        for label, _s in FILTERS:
            self.filter.addItem(label)
        v.addLayout(hbox(muted("Afficher :", False), self.filter, stretch_end=True))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Instruction", "État", "Créée", "Durée", "Vérifiée"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.verticalHeader().hide()
        v.addWidget(self.table, 2)
        self.detail = QPlainTextEdit(); self.detail.setReadOnly(True); v.addWidget(self.detail, 2)
        self.btn_stop, self.btn_pause = button("Arrêter", danger=True), button("Pause / Reprendre")
        self.btn_retry, self.btn_delete = button("Relancer cette instruction", primary=True), button("Supprimer")
        row = hbox(self.btn_stop, self.btn_pause, self.btn_retry, self.btn_delete, stretch_end=True)
        if not read_only:
            v.addLayout(row)
        else:
            for b in (self.btn_stop, self.btn_pause, self.btn_retry, self.btn_delete):
                b.hide()
        self._ids: list[str] = []
        self.filter.currentIndexChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self._show_detail)
        self.btn_stop.clicked.connect(self.engine.stop); self.btn_pause.clicked.connect(self.engine.toggle_pause)
        self.btn_retry.clicked.connect(self._retry); self.btn_delete.clicked.connect(self._delete)
        self.engine.task_changed.connect(lambda *_: self.refresh())
        self.refresh()

    def _sel(self):
        r = self.table.currentRow()
        return self.engine.tasks.get(self._ids[r]) if 0 <= r < len(self._ids) else None

    def refresh(self) -> None:
        keep = self._ids[self.table.currentRow()] if 0 <= self.table.currentRow() < len(self._ids) else None
        wanted = FILTERS[self.filter.currentIndex()][1]
        tasks = [t for t in self.engine.tasks.list(300) if wanted is None or t.status in wanted]
        self._ids = [t.id for t in tasks]
        self.table.setRowCount(len(tasks))
        for r, t in enumerate(tasks):
            end = t.finished_at or datetime.now().timestamp()
            dur = f"{int(end - t.created_at)} s"
            for c, txt in enumerate((t.instruction, STATUS_FR[t.status.value], f"{datetime.fromtimestamp(t.created_at):%d/%m %H:%M}",
                                     dur, "✓" if t.verified else "—")):
                self.table.setItem(r, c, QTableWidgetItem(txt))
            if t.id == keep:
                self.table.selectRow(r)
        self._show_detail()

    def _show_detail(self) -> None:
        t = self._sel()
        self.detail.setPlainText(describe_task(t) if t else "Sélectionnez une tâche pour voir son détail.")
        self.btn_stop.setEnabled(bool(t and t.status.active and self.engine.busy))
        self.btn_pause.setEnabled(bool(t and t.status.active and self.engine.busy))
        self.btn_retry.setEnabled(bool(t and not t.status.active and not self.engine.busy))
        self.btn_delete.setEnabled(bool(t and not t.status.active))

    def _retry(self) -> None:
        t = self._sel()
        if t:
            self.orch.submit(t.instruction)

    def _delete(self) -> None:
        t = self._sel()
        if t:
            self.engine.tasks.delete(t.id); self.refresh()
