"""DevPulse: Lightweight Task & Issue Triage REST API (Python stdlib + SQLite)."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

VALID_STATUSES = {"open", "in_progress", "done"}
VALID_PRIORITIES = {"low", "medium", "high"}

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class TaskStore:
    """Thread-safe SQLite repository for tasks."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'open',
                priority TEXT NOT NULL DEFAULT 'medium',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "description": row["description"],
            "status": row["status"],
            "priority": row["priority"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_tasks(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        query: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            if status not in VALID_STATUSES:
                raise ValueError(f"Invalid status: {status}")
            clauses.append("status = ?")
            params.append(status)
        if priority:
            if priority not in VALID_PRIORITIES:
                raise ValueError(f"Invalid priority: {priority}")
            clauses.append("priority = ?")
            params.append(priority)
        if query:
            clauses.append("(LOWER(title) LIKE ? OR LOWER(description) LIKE ?)")
            like = f"%{query.strip().lower()}%"
            params.extend([like, like])

        sql = "SELECT * FROM tasks"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id DESC"

        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        return self._row_to_dict(row) if row else None

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        title = str(payload.get("title", "")).strip()
        if not title:
            raise ValueError("title is required and cannot be empty")
        if len(title) > 140:
            raise ValueError("title must be 140 characters or fewer")

        description = str(payload.get("description", "")).strip()
        status = str(payload.get("status", "open")).strip().lower()
        priority = str(payload.get("priority", "medium")).strip().lower()

        if status not in VALID_STATUSES:
            raise ValueError(f"status must be one of {sorted(VALID_STATUSES)}")
        if priority not in VALID_PRIORITIES:
            raise ValueError(f"priority must be one of {sorted(VALID_PRIORITIES)}")

        now = datetime.now(timezone.utc).isoformat()
        cur = self._conn.execute(
            """
            INSERT INTO tasks (title, description, status, priority, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (title, description, status, priority, now, now),
        )
        self._conn.commit()
        created = self.get_task(int(cur.lastrowid))
        assert created is not None
        return created

    def update_task(self, task_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_task(task_id)
        if not existing:
            return None

        title = existing["title"]
        if "title" in payload:
            title = str(payload["title"]).strip()
            if not title:
                raise ValueError("title cannot be empty")
            if len(title) > 140:
                raise ValueError("title must be 140 characters or fewer")

        description = (
            str(payload["description"]).strip()
            if "description" in payload
            else existing["description"]
        )
        status = (
            str(payload["status"]).strip().lower()
            if "status" in payload
            else existing["status"]
        )
        priority = (
            str(payload["priority"]).strip().lower()
            if "priority" in payload
            else existing["priority"]
        )

        if status not in VALID_STATUSES:
            raise ValueError(f"status must be one of {sorted(VALID_STATUSES)}")
        if priority not in VALID_PRIORITIES:
            raise ValueError(f"priority must be one of {sorted(VALID_PRIORITIES)}")

        now = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            """
            UPDATE tasks
            SET title = ?, description = ?, status = ?, priority = ?, updated_at = ?
            WHERE id = ?
            """,
            (title, description, status, priority, now, task_id),
        )
        self._conn.commit()
        return self.get_task(task_id)

    def delete_task(self, task_id: int) -> bool:
        cur = self._conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def stats(self) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM tasks GROUP BY status"
        ).fetchall()
        counts = {"open": 0, "in_progress": 0, "done": 0}
        for r in rows:
            counts[r["status"]] = r["cnt"]
        counts["total"] = sum(counts.values())
        return counts


def make_handler(store: TaskStore) -> type[BaseHTTPRequestHandler]:
    class DevPulseHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            if os.environ.get("DEVPULSE_QUIET") == "1":
                return
            super().log_message(format, *args)

        def _send_json(self, status: int, body: Any) -> None:
            data = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _send_file(self, file_path: Path, content_type: str) -> None:
            if not file_path.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return
            data = file_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                raise ValueError("Request body is required")
            if length > 100_000:
                raise ValueError("Request body too large")
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError("Invalid JSON payload") from exc
            if not isinstance(parsed, dict):
                raise ValueError("JSON body must be an object")
            return parsed

        def _parse_task_id(self, path: str) -> int | None:
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "tasks":
                try:
                    return int(parts[2])
                except ValueError:
                    return None
            return None

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                self._send_file(FRONTEND_DIR / "index.html", "text/html; charset=utf-8")
                return
            if path == "/styles.css":
                self._send_file(FRONTEND_DIR / "styles.css", "text/css; charset=utf-8")
                return
            if path == "/app.js":
                self._send_file(
                    FRONTEND_DIR / "app.js", "application/javascript; charset=utf-8"
                )
                return

            if path == "/api/health":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
                return

            if path == "/api/stats":
                self._send_json(HTTPStatus.OK, store.stats())
                return

            if path == "/api/tasks":
                qs = parse_qs(parsed.query)
                try:
                    tasks = store.list_tasks(
                        status=qs.get("status", [None])[0],
                        priority=qs.get("priority", [None])[0],
                        query=qs.get("q", [None])[0],
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, {"tasks": tasks})
                return

            task_id = self._parse_task_id(path)
            if task_id is not None:
                task = store.get_task(task_id)
                if not task:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Task not found"})
                    return
                self._send_json(HTTPStatus.OK, task)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Route not found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path != "/api/tasks":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Route not found"})
                return
            try:
                payload = self._read_json_body()
                task = store.create_task(payload)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.CREATED, task)

        def do_PATCH(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            task_id = self._parse_task_id(parsed.path)
            if task_id is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Route not found"})
                return
            try:
                payload = self._read_json_body()
                updated = store.update_task(task_id, payload)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            if not updated:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Task not found"})
                return
            self._send_json(HTTPStatus.OK, updated)

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            task_id = self._parse_task_id(parsed.path)
            if task_id is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Route not found"})
                return
            if not store.delete_task(task_id):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Task not found"})
                return
            self._send_json(HTTPStatus.OK, {"deleted": task_id})

    return DevPulseHandler


def create_server(
    host: str = "127.0.0.1", port: int = 8080, db_path: str | Path = "devpulse.db"
) -> tuple[ThreadingHTTPServer, TaskStore]:
    store = TaskStore(db_path=db_path)
    server = ThreadingHTTPServer((host, port), make_handler(store))
    return server, store


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    db_path = Path(__file__).resolve().parent.parent / "devpulse.db"
    server, store = create_server(port=port, db_path=db_path)
    print(f"DevPulse running at http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()


if __name__ == "__main__":
    main()
