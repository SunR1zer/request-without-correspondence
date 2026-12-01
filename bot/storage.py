"""Сохранение подтверждённых заявок в локальной базе SQLite."""
import json
from contextlib import closing
import sqlite3
from pathlib import Path


class Storage:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                kind TEXT NOT NULL, answers TEXT NOT NULL, status TEXT NOT NULL
            )''')

    def save(self, form):
        with closing(sqlite3.connect(self.path)) as db, db:
            cursor = db.execute(
                'INSERT INTO requests (kind, answers, status) VALUES (?, ?, ?)',
                (form.kind, json.dumps(form.answers, ensure_ascii=False), 'pending'),
            )
            return cursor.lastrowid

    def set_status(self, request_id, status):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('UPDATE requests SET status = ? WHERE id = ?', (status, request_id))

    def get(self, request_id):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            row = db.execute('SELECT * FROM requests WHERE id = ?', (request_id,)).fetchone()
            return dict(row) if row else None
