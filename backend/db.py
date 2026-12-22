import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, id);
"""


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        with connection:
            yield connection
    finally:
        connection.close()


def now() -> str:
    return datetime.now(UTC).isoformat()


def create_conversation(path: Path) -> int:
    with connect(path) as connection:
        cursor = connection.execute(
            "INSERT INTO conversations (created_at) VALUES (?)", (now(),)
        )
        return cursor.lastrowid


def conversation_exists(path: Path, conversation_id: int) -> bool:
    with connect(path) as connection:
        row = connection.execute(
            "SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()
        return row is not None


def add_message(path: Path, conversation_id: int, role: str, content: str) -> None:
    with connect(path) as connection:
        connection.execute(
            "INSERT INTO messages (conversation_id, role, content, created_at)"
            " VALUES (?, ?, ?, ?)",
            (conversation_id, role, content, now()),
        )


def list_messages(path: Path, conversation_id: int) -> list[dict]:
    with connect(path) as connection:
        rows = connection.execute(
            "SELECT role, content, created_at FROM messages"
            " WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        )
        return [dict(row) for row in rows]


def list_conversations(path: Path) -> list[dict]:
    with connect(path) as connection:
        rows = connection.execute(
            "SELECT id, created_at, coalesce((SELECT substr(content, 1, 60) FROM messages"
            " WHERE conversation_id = conversations.id AND role = 'user'"
            " ORDER BY id LIMIT 1), '') AS title"
            " FROM conversations ORDER BY id DESC"
        )
        return [dict(row) for row in rows]
