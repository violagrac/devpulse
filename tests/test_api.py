"""Automated integration & unit tests for the DevPulse REST API and frontend routes."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app import create_server


class DevPulseAPITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ["DEVPULSE_QUIET"] = "1"
        cls.server, cls.store = create_server(host="127.0.0.1", port=0, db_path=":memory:")
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.store.close()

    def setUp(self) -> None:
        # Clear table before each test for isolation
        self.store._conn.execute("DELETE FROM tasks")
        self.store._conn.commit()

    def _request(
        self, method: str, path: str, body: dict | None = None
    ) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_health_and_frontend_assets(self) -> None:
        status, body = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "ok"})

        with urlopen(f"{self.base_url}/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("DevPulse", html)

    def test_crud_lifecycle(self) -> None:
        # Create
        status, created = self._request(
            "POST",
            "/api/tasks",
            {
                "title": "Fix navbar overflow",
                "description": "Occurs on 375px screens",
                "priority": "high",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(created["status"], "open")
        self.assertEqual(created["priority"], "high")
        task_id = created["id"]

        # Read single
        status, fetched = self._request("GET", f"/api/tasks/{task_id}")
        self.assertEqual(status, 200)
        self.assertEqual(fetched["title"], "Fix navbar overflow")

        # Update
        status, updated = self._request(
            "PATCH",
            f"/api/tasks/{task_id}",
            {"status": "done", "priority": "low"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["status"], "done")
        self.assertEqual(updated["priority"], "low")

        # Delete
        status, deleted = self._request("DELETE", f"/api/tasks/{task_id}")
        self.assertEqual(status, 200)
        self.assertEqual(deleted, {"deleted": task_id})

        # Confirm gone
        status, _ = self._request("GET", f"/api/tasks/{task_id}")
        self.assertEqual(status, 404)

    def test_filtering_search_and_stats(self) -> None:
        self._request("POST", "/api/tasks", {"title": "Python scraper", "priority": "high", "status": "open"})
        self._request("POST", "/api/tasks", {"title": "React modal bug", "priority": "medium", "status": "in_progress"})
        self._request("POST", "/api/tasks", {"title": "Write unit tests", "priority": "high", "status": "done"})

        status, high_tasks = self._request("GET", "/api/tasks?priority=high")
        self.assertEqual(status, 200)
        self.assertEqual(len(high_tasks["tasks"]), 2)

        status, search_tasks = self._request("GET", "/api/tasks?q=react")
        self.assertEqual(status, 200)
        self.assertEqual(len(search_tasks["tasks"]), 1)
        self.assertEqual(search_tasks["tasks"][0]["title"], "React modal bug")

        status, stats = self._request("GET", "/api/stats")
        self.assertEqual(status, 200)
        self.assertEqual(stats, {"open": 1, "in_progress": 1, "done": 1, "total": 3})

    def test_validation_errors(self) -> None:
        status, err = self._request("POST", "/api/tasks", {"title": "   "})
        self.assertEqual(status, 400)
        self.assertIn("title", err["error"])

        status, err = self._request("POST", "/api/tasks", {"title": "Valid", "priority": "urgent"})
        self.assertEqual(status, 400)
        self.assertIn("priority", err["error"])

        status, err = self._request("GET", "/api/tasks?status=invalid")
        self.assertEqual(status, 400)
        self.assertIn("Invalid status", err["error"])

        status, err = self._request("PATCH", "/api/tasks/99999", {"status": "done"})
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
