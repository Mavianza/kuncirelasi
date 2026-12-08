"""Arsip lokal SQLite. Penyimpanan nama dan isi berjalan dalam satu transaksi."""

from contextlib import closing
import sqlite3
from pathlib import Path
from unicodedata import normalize

from .model import Schema


MAX_SNAPSHOTS = 50


class ArchiveConflict(ValueError):
    pass


class Archive:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    name_key TEXT NOT NULL UNIQUE,
                    attributes TEXT NOT NULL,
                    dependencies TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                )
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=3)
        db.row_factory = sqlite3.Row
        return db

    def save(self, name: str, schema: Schema):
        fields = schema.editor_data()
        name_key = normalize("NFC", name.casefold())
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM snapshots WHERE name_key = ?", (name_key,)).fetchone():
                raise ArchiveConflict("Nama skema sudah dipakai. Gunakan nama lain untuk menyimpan salinan.")
            if db.execute("SELECT count(*) FROM snapshots").fetchone()[0] >= MAX_SNAPSHOTS:
                raise ArchiveConflict(f"Arsip penuh ({MAX_SNAPSHOTS} skema). Hapus satu salinan terlebih dahulu.")
            cursor = db.execute(
                "INSERT INTO snapshots(name, name_key, attributes, dependencies) VALUES (?, ?, ?, ?)",
                (name, name_key, fields["attributes"], fields["dependencies"]),
            )
            return cursor.lastrowid

    def list(self):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT id, name, created_at FROM snapshots ORDER BY id DESC").fetchall()
            return [dict(row) for row in rows]

    def get(self, key):
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT id, name, attributes, dependencies, created_at FROM snapshots WHERE id = ?",
                (key,),
            ).fetchone()
            return dict(row) if row else None

    def remove(self, key):
        with closing(self.connect()) as db, db:
            return db.execute("DELETE FROM snapshots WHERE id = ?", (key,)).rowcount == 1
