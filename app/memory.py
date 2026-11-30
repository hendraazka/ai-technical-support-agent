
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "conversations.db"


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversations_chat
            ON conversations(chat_id, id)
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                requested_by INTEGER NOT NULL,
                action TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending', 'approved', 'rejected')),
                decided_by INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                decided_at DATETIME
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS approval_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                approval_id INTEGER NOT NULL,
                event_type TEXT NOT NULL
                    CHECK(event_type IN ('requested', 'approved', 'rejected')),
                actor_id INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (approval_id)
                    REFERENCES approvals(id)
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_approval_events_approval
            ON approval_events(approval_id, id)
        """)

        # Prevent modification of existing audit events.
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS approval_events_no_update
            BEFORE UPDATE ON approval_events
            BEGIN
                SELECT RAISE(ABORT, 'Approval events are immutable');
            END
        """)

        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS approval_events_no_delete
            BEFORE DELETE ON approval_events
            BEGIN
                SELECT RAISE(ABORT, 'Approval events are immutable');
            END
        """)


def get_history(chat_id: int, limit: int = 10) -> list[dict[str, str]]:
    with _connect() as conn:
        rows = conn.execute("""
            SELECT role, content
            FROM conversations
            WHERE chat_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (chat_id, limit)).fetchall()

    return [
        {"role": role, "content": content}
        for role, content in reversed(rows)
    ]


def save_turn(chat_id: int, user_message: str, assistant_message: str):
    with _connect() as conn:
        conn.executemany("""
            INSERT INTO conversations (chat_id, role, content)
            VALUES (?, ?, ?)
        """, [
            (chat_id, "user", user_message),
            (chat_id, "assistant", assistant_message),
        ])


def clear_history(chat_id: int):
    with _connect() as conn:
        conn.execute(
            "DELETE FROM conversations WHERE chat_id = ?",
            (chat_id,),
        )


def create_approval(
    chat_id: int,
    requested_by: int,
    action: str,
) -> int:
    if not action or not action.strip():
        raise ValueError("Approval action cannot be empty.")

    with _connect() as conn:
        cursor = conn.execute("""
            INSERT INTO approvals (chat_id, requested_by, action)
            VALUES (?, ?, ?)
        """, (chat_id, requested_by, action.strip()))

        approval_id = cursor.lastrowid

        # Same transaction as approval creation.
        conn.execute("""
            INSERT INTO approval_events
                (approval_id, event_type, actor_id)
            VALUES (?, 'requested', ?)
        """, (approval_id, requested_by))

        return approval_id


def get_approval(approval_id: int):
    with _connect() as conn:
        conn.row_factory = sqlite3.Row

        row = conn.execute("""
            SELECT *
            FROM approvals
            WHERE id = ?
        """, (approval_id,)).fetchone()

    return dict(row) if row else None


def decide_approval(
    approval_id: int,
    decided_by: int,
    decision: str,
) -> bool:
    if decision not in ("approved", "rejected"):
        raise ValueError("Decision must be approved or rejected.")

    with _connect() as conn:
        cursor = conn.execute("""
            UPDATE approvals
            SET status = ?,
                decided_by = ?,
                decided_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND status = 'pending'
        """, (decision, decided_by, approval_id))

        if cursor.rowcount != 1:
            return False

        # Only record an event when the decision succeeds.
        conn.execute("""
            INSERT INTO approval_events
                (approval_id, event_type, actor_id)
            VALUES (?, ?, ?)
        """, (approval_id, decision, decided_by))

        return True


def get_approval_history(
    chat_id: int,
    limit: int = 10,
) -> list[dict]:
    with _connect() as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT
                id,
                requested_by,
                action,
                status,
                decided_by,
                created_at,
                decided_at
            FROM approvals
            WHERE chat_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (chat_id, limit)).fetchall()

    return [dict(row) for row in rows]


def get_approval_events(
    chat_id: int,
    approval_id: int,
) -> list[dict]:
    with _connect() as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT
                e.id,
                e.approval_id,
                e.event_type,
                e.actor_id,
                e.created_at
            FROM approval_events AS e
            INNER JOIN approvals AS a
                ON a.id = e.approval_id
            WHERE a.chat_id = ?
              AND a.id = ?
            ORDER BY e.id ASC
        """, (chat_id, approval_id)).fetchall()

    return [dict(row) for row in rows]
