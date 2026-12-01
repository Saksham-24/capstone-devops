"""Database layer supporting PostgreSQL (production) and SQLite (local/test) with startup retry."""

from contextlib import contextmanager
import os
import sqlite3
import time
from typing import Any


def _is_postgres(db_url: str) -> bool:
    return db_url.startswith("postgresql://") or db_url.startswith("postgres://")


class TaskStore:
    """Thread-safe task persistence adapter for PostgreSQL and SQLite."""

    def __init__(self, db_url: str | None = None):
        self.db_url = db_url or os.getenv("DATABASE_URL", "sqlite:///tasks.db")
        self.postgres = _is_postgres(self.db_url)

    @contextmanager
    def _connect(self):
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row

            conn = psycopg.connect(self.db_url, row_factory=dict_row, connect_timeout=3)
        else:
            path = self.db_url.removeprefix("sqlite:///") or ":memory:"
            if path != ":memory:":
                parent = os.path.dirname(path)
                if parent:
                    os.makedirs(parent, exist_ok=True)
            conn = sqlite3.connect(path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        if self.postgres:
            ddl = """
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """
        else:
            ddl = """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """
        with self._connect() as conn:
            conn.execute(ddl)
            if not self.postgres:
                conn.commit()

    def wait_for_db(self, retries: int = 5, base_delay: float = 0.5) -> None:
        """Retry DB connection with exponential backoff to handle NetworkPolicy startup races."""
        last_err: Exception | None = None
        for attempt in range(retries):
            try:
                self.init_schema()
                return
            except Exception as err:
                last_err = err
                if attempt < retries - 1:
                    time.sleep(base_delay * (2**attempt))
        if last_err is not None:
            raise last_err

    def ping(self) -> bool:
        with self._connect() as conn:
            cur = conn.execute("SELECT 1")
            cur.fetchone()
        return True

    def list_tasks(self, priority: str | None = None) -> list[dict[str, Any]]:
        placeholder = "%s" if self.postgres else "?"
        with self._connect() as conn:
            if priority:
                rows = conn.execute(
                    f"SELECT id, title, priority, status, created_at FROM tasks "
                    f"WHERE priority = {placeholder} ORDER BY id ASC",
                    (priority,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, title, priority, status, created_at FROM tasks ORDER BY id ASC"
                ).fetchall()
        return [dict(r) for r in rows]

    def create_task(self, title: str, priority: str, status: str, created_at: str) -> dict[str, Any]:
        placeholder = "%s" if self.postgres else "?"
        with self._connect() as conn:
            if self.postgres:
                row = conn.execute(
                    "INSERT INTO tasks (title, priority, status, created_at) "
                    "VALUES (%s, %s, %s, %s) RETURNING id, title, priority, status, created_at",
                    (title, priority, status, created_at),
                ).fetchone()
                return dict(row)
            cur = conn.execute(
                f"INSERT INTO tasks (title, priority, status, created_at) "
                f"VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder})",
                (title, priority, status, created_at),
            )
            conn.commit()
            row = conn.execute(
                "SELECT id, title, priority, status, created_at FROM tasks WHERE id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        placeholder = "%s" if self.postgres else "?"
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT id, title, priority, status, created_at FROM tasks WHERE id = {placeholder}",
                (task_id,),
            ).fetchone()
        return dict(row) if row else None

    def update_task(self, task_id: int, status: str | None = None, priority: str | None = None) -> dict[str, Any] | None:
        existing = self.get_task(task_id)
        if not existing:
            return None
        new_status = status or existing["status"]
        new_priority = priority or existing["priority"]
        placeholder = "%s" if self.postgres else "?"
        with self._connect() as conn:
            conn.execute(
                f"UPDATE tasks SET status = {placeholder}, priority = {placeholder} WHERE id = {placeholder}",
                (new_status, new_priority, task_id),
            )
            if not self.postgres:
                conn.commit()
        return self.get_task(task_id)

    def delete_task(self, task_id: int) -> bool:
        placeholder = "%s" if self.postgres else "?"
        with self._connect() as conn:
            cur = conn.execute(f"DELETE FROM tasks WHERE id = {placeholder}", (task_id,))
            if not self.postgres:
                conn.commit()
            return cur.rowcount > 0
