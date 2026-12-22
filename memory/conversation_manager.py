"""Conversations et messages (SQLite local)."""
from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Message:
    id: int
    conversation_id: int
    task_id: str
    role: str
    text: str
    ts: float


@dataclass
class Conversation:
    id: int
    title: str
    created_at: float
    updated_at: float


class ConversationManager:
    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._db.executescript(
            "CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY, title TEXT, created_at REAL, updated_at REAL);"
            "CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, conversation_id INTEGER, task_id TEXT,"
            " role TEXT, text TEXT, ts REAL);")
        self._db.commit()
        self.current_id: int | None = None

    def new_conversation(self, title: str = "Nouvelle conversation") -> int:
        now = time.time()
        with self._lock:
            cur = self._db.execute("INSERT INTO conversations(title,created_at,updated_at) VALUES(?,?,?)", (title, now, now))
            self._db.commit()
            self.current_id = cur.lastrowid
            return self.current_id

    def add(self, role: str, text: str, task_id: str = "") -> Message:
        if self.current_id is None:
            self.new_conversation()
        now = time.time()
        with self._lock:
            cur = self._db.execute("INSERT INTO messages(conversation_id,task_id,role,text,ts) VALUES(?,?,?,?,?)",
                                   (self.current_id, task_id, role, text, now))
            row = self._db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?", (self.current_id,)).fetchone()
            if role == "user" and row[0] == 1:                     # le premier message nomme la conversation
                self._db.execute("UPDATE conversations SET title=? WHERE id=?", (text[:60], self.current_id))
            self._db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, self.current_id))
            self._db.commit()
            return Message(cur.lastrowid, self.current_id, task_id, role, text, now)

    def conversations(self) -> list[Conversation]:
        with self._lock:
            rows = self._db.execute("SELECT id,title,created_at,updated_at FROM conversations ORDER BY updated_at DESC").fetchall()
        return [Conversation(*r) for r in rows]

    def messages(self, conversation_id: int) -> list[Message]:
        with self._lock:
            rows = self._db.execute("SELECT id,conversation_id,task_id,role,text,ts FROM messages WHERE conversation_id=? ORDER BY id",
                                    (conversation_id,)).fetchall()
        return [Message(*r) for r in rows]

    def delete(self, conversation_id: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM messages WHERE conversation_id=?", (conversation_id,))
            self._db.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))
            self._db.commit()
        if self.current_id == conversation_id:
            self.current_id = None

    def clear_all(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM messages"); self._db.execute("DELETE FROM conversations"); self._db.commit()
        self.current_id = None

    def purge_older_than(self, days: int) -> int:
        if days <= 0:
            return 0
        cutoff = time.time() - days * 86400
        with self._lock:
            ids = [r[0] for r in self._db.execute("SELECT id FROM conversations WHERE updated_at<?", (cutoff,)).fetchall()]
            for i in ids:
                self._db.execute("DELETE FROM messages WHERE conversation_id=?", (i,))
                self._db.execute("DELETE FROM conversations WHERE id=?", (i,))
            self._db.commit()
        return len(ids)

    def close(self) -> None:
        with self._lock:
            self._db.close()
