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
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    pages INTEGER,
    created_at TEXT NOT NULL
);
-- Category M keeps Bangla vowel signs inside words.
CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(
    words, text UNINDEXED, document_id UNINDEXED, page UNINDEXED,
    tokenize = "porter unicode61 remove_diacritics 0 categories 'L* N* Co M*'"
);
CREATE TABLE IF NOT EXISTS sources (
    message_id INTEGER NOT NULL REFERENCES messages(id),
    number INTEGER NOT NULL,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    page INTEGER,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sources_by_message ON sources(message_id, number);
CREATE INDEX IF NOT EXISTS sources_by_document ON sources(document_id);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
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


def add_message(
    path: Path, conversation_id: int, role: str, content: str, sources: list[dict] = ()
) -> None:
    with connect(path) as connection:
        message = connection.execute(
            "INSERT INTO messages (conversation_id, role, content, created_at)"
            " VALUES (?, ?, ?, ?)",
            (conversation_id, role, content, now()),
        ).lastrowid
        # A file may have been removed while the reply was being written.
        connection.executemany(
            "INSERT INTO sources SELECT :message, :number, id, :name, :page, :text"
            " FROM documents WHERE id = :document_id",
            [{"message": message, **source} for source in sources],
        )


def list_messages(path: Path, conversation_id: int) -> list[dict]:
    with connect(path) as connection:
        messages = {
            row["id"]: {key: row[key] for key in ("role", "content", "created_at")}
            for row in connection.execute(
                "SELECT id, role, content, created_at FROM messages"
                " WHERE conversation_id = ? ORDER BY id",
                (conversation_id,),
            )
        }
        for row in connection.execute(
            "SELECT message_id, number, sources.name, page, text FROM sources"
            " JOIN messages ON messages.id = message_id"
            " WHERE conversation_id = ? ORDER BY message_id, number",
            (conversation_id,),
        ):
            source = dict(row)
            messages[source.pop("message_id")].setdefault("sources", []).append(source)
        return list(messages.values())


def list_conversations(path: Path) -> list[dict]:
    with connect(path) as connection:
        rows = connection.execute(
            "SELECT id, created_at, coalesce((SELECT substr(content, 1, 60) FROM messages"
            " WHERE conversation_id = conversations.id AND role = 'user'"
            " ORDER BY id LIMIT 1), '') AS title"
            " FROM conversations ORDER BY id DESC"
        )
        return [dict(row) for row in rows]


MAX_MEMORIES = 50
MAX_MEMORY_CHARS = 200


def add_memory(path: Path, text: str) -> str | None:
    """Returns what is wrong, or None when the fact is saved."""
    if len(text) > MAX_MEMORY_CHARS:
        return f"the fact is longer than {MAX_MEMORY_CHARS} characters."
    with connect(path) as connection:
        if connection.execute("SELECT 1 FROM memories WHERE text = ?", (text,)).fetchone():
            return None
        count = connection.execute("SELECT count(*) FROM memories").fetchone()[0]
        if count >= MAX_MEMORIES:
            return "memory is full. The user can remove facts in the Memory list."
        connection.execute(
            "INSERT INTO memories (text, created_at) VALUES (?, ?)", (text, now())
        )
    return None


def list_memories(path: Path) -> list[dict]:
    with connect(path) as connection:
        rows = connection.execute("SELECT id, text FROM memories ORDER BY id")
        return [dict(row) for row in rows]


def remove_memory(path: Path, memory_id: int) -> bool:
    with connect(path) as connection:
        return connection.execute("DELETE FROM memories WHERE id = ?", (memory_id,)).rowcount > 0
