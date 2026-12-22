"""Tâches persistées dans SQLite (local uniquement)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .states import TaskStatus


@dataclass
class Task:
    id: str
    instruction: str
    status: TaskStatus = TaskStatus.PENDING
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    actions: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    result: str = ""
    verified: bool = False     # un succès n'est « vérifié » que si l'agent l'a confirmé

    def to_dict(self) -> dict:
        return {"id": self.id, "instruction": self.instruction, "status": self.status.value,
                "created_at": self.created_at, "finished_at": self.finished_at,
                "actions": list(self.actions), "errors": list(self.errors),
                "result": self.result, "verified": self.verified}


class TaskManager:
    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, instruction TEXT, status TEXT,"
            " created_at REAL, finished_at REAL, actions TEXT, errors TEXT, result TEXT, verified INTEGER)")
        self._db.commit()
        self._mark_interrupted()

    def _mark_interrupted(self) -> None:
        """Au démarrage, toute tâche restée active a été interrompue par un arrêt brutal."""
        with self._lock:
            self._db.execute(
                "UPDATE tasks SET status=?, finished_at=?, errors=? WHERE status IN (?,?,?)",
                (TaskStatus.CANCELLED.value, time.time(),
                 json.dumps(["Interrompue : Skydock s'est arrêté avant la fin de la tâche."]),
                 TaskStatus.PENDING.value, TaskStatus.RUNNING.value, TaskStatus.PAUSED.value))
            self._db.commit()

    def create(self, instruction: str) -> Task:
        task = Task(id=uuid.uuid4().hex[:12], instruction=instruction)
        self._save(task, insert=True)
        return task

    def update(self, task: Task) -> None:
        self._save(task, insert=False)

    def _save(self, t: Task, insert: bool) -> None:
        row = (t.instruction, t.status.value, t.created_at, t.finished_at,
               json.dumps(t.actions, ensure_ascii=False), json.dumps(t.errors, ensure_ascii=False),
               t.result, int(t.verified))
        with self._lock:
            if insert:
                self._db.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?)", (t.id, *row))
            else:
                self._db.execute(
                    "UPDATE tasks SET instruction=?, status=?, created_at=?, finished_at=?, actions=?,"
                    " errors=?, result=?, verified=? WHERE id=?", (*row, t.id))
            self._db.commit()

    def get(self, task_id: str) -> Task | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return self._row(r) if r else None

    def list(self, limit: int = 200) -> list[Task]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._row(r) for r in rows]

    def clear_history(self) -> int:
        with self._lock:
            cur = self._db.execute("DELETE FROM tasks WHERE status NOT IN (?,?,?)",
                                   (TaskStatus.PENDING.value, TaskStatus.RUNNING.value, TaskStatus.PAUSED.value))
            self._db.commit()
            return cur.rowcount

    def delete(self, task_id: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM tasks WHERE id=? AND status NOT IN (?,?,?)",
                             (task_id, TaskStatus.PENDING.value, TaskStatus.RUNNING.value, TaskStatus.PAUSED.value))
            self._db.commit()

    def purge_older_than(self, days: int) -> int:
        if days <= 0:
            return 0
        with self._lock:
            cur = self._db.execute("DELETE FROM tasks WHERE finished_at IS NOT NULL AND finished_at < ?", (time.time() - days * 86400,))
            self._db.commit()
            return cur.rowcount

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @staticmethod
    def _row(r) -> Task:
        return Task(id=r[0], instruction=r[1], status=TaskStatus(r[2]), created_at=r[3], finished_at=r[4],
                    actions=json.loads(r[5] or "[]"), errors=json.loads(r[6] or "[]"),
                    result=r[7] or "", verified=bool(r[8]))
