"""Automated integration tests for the My-plane REST API and static frontend."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from backend.api import create_server


class MyplaneAPITestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_my_plane.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path, seed=True)
        host, port = self.server.server_address[:2]
        self.base_url = f"http://{host}:{port}"
        self.opener = build_opener(ProxyHandler({}))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.tmpdir.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict | str]:
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                try:
                    return resp.status, json.loads(raw)
                except json.JSONDecodeError:
                    return resp.status, raw
        except HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw)

    def test_health_and_frontend_served(self) -> None:
        status, data = self._req("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["app"], "My-plane")

        html_status, html = self._req("GET", "/")
        self.assertEqual(html_status, 200)
        self.assertIn("My-plane", html)

        for asset in (
            "/css/tokens.css",
            "/css/base.css",
            "/css/components.css",
            "/js/app.js",
            "/js/api.js",
            "/js/card.js",
            "/js/markdown.js",
            "/js/ui.js",
            "/js/views/plane.js",
            "/js/views/daily.js",
            "/js/views/notes.js",
            "/js/views/board.js",
            "/js/views/apiLab.js",
            "/assets/favicon.svg",
        ):
            st, _ = self._req("GET", asset)
            self.assertEqual(st, 200, f"Asset failed to load: {asset}")

    def test_full_item_crud_and_filters(self) -> None:
        # Starter items seeded
        status, listing = self._req("GET", "/api/items")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(listing["count"], 4)

        # Create
        status, created = self._req(
            "POST",
            "/api/items",
            {
                "title": "Flight plane Alpha",
                "content": "Ship **My-plane** API v1",
                "item_type": "note",
                "status": "todo",
                "priority": "high",
                "color": "emerald",
                "tags": ["Alpha", "API"],
                "pinned": True,
            },
        )
        self.assertEqual(status, 201)
        item_id = created["id"]
        self.assertEqual(created["tags"], ["alpha", "api"])

        # Search filter
        status, filtered = self._req("GET", "/api/items?q=Flight%20plane%20Alpha&tag=alpha")
        self.assertEqual(status, 200)
        self.assertEqual(filtered["count"], 1)

        # Partial update
        status, updated = self._req("PATCH", f"/api/items/{item_id}", {"status": "in_progress"})
        self.assertEqual(status, 200)
        self.assertEqual(updated["status"], "in_progress")

        # Drag position
        status, moved = self._req("PATCH", f"/api/items/{item_id}/position", {"pos_x": 260, "pos_y": 140})
        self.assertEqual(status, 200)
        self.assertEqual(moved["pos_x"], 260)
        self.assertEqual(moved["pos_y"], 140)

        # Duplicate
        status, copy = self._req("POST", f"/api/items/{item_id}/duplicate", {})
        self.assertEqual(status, 201)
        self.assertIn("(Copy)", copy["title"])

        # Delete both
        status, deleted = self._req("DELETE", f"/api/items/{item_id}")
        self.assertEqual(status, 200)
        self.assertTrue(deleted["deleted"])
        self._req("DELETE", f"/api/items/{copy['id']}")

        # Missing item -> 404
        status, err = self._req("GET", f"/api/items/{item_id}")
        self.assertEqual(status, 404)
        self.assertEqual(err["error"]["code"], "not_found")

    def test_checklist_and_counter_actions(self) -> None:
        _, item = self._req(
            "POST",
            "/api/items",
            {
                "title": "Routine Tracker",
                "item_type": "tracker",
                "counter_value": 2,
                "counter_target": 5,
                "counter_unit": "laps",
                "checklist": ["Warm up"],
            },
        )
        iid = item["id"]

        # Increment counter
        status, inc = self._req("POST", f"/api/items/{iid}/counter", {"delta": 3})
        self.assertEqual(status, 200)
        self.assertEqual(inc["counter_value"], 5)

        # Reset counter
        status, rst = self._req("POST", f"/api/items/{iid}/counter", {"reset": True})
        self.assertEqual(status, 200)
        self.assertEqual(rst["counter_value"], 0)

        # Add, toggle, delete checklist entry
        status, with_entry = self._req("POST", f"/api/items/{iid}/checklist", {"text": "Cool down"})
        self.assertEqual(status, 201)
        self.assertEqual(len(with_entry["checklist"]), 2)
        cid = with_entry["checklist"][1]["id"]

        status, toggled = self._req("PATCH", f"/api/items/{iid}/checklist/{cid}", {"done": True})
        self.assertEqual(status, 200)
        self.assertTrue(toggled["checklist"][1]["done"])

        status, removed = self._req("DELETE", f"/api/items/{iid}/checklist/{cid}")
        self.assertEqual(status, 200)
        self.assertEqual(len(removed["checklist"]), 1)

    def test_stats_settings_arrange_and_export_import(self) -> None:
        status, stats = self._req("GET", "/api/stats")
        self.assertEqual(status, 200)
        self.assertIn("by_status", stats)
        self.assertIn("checklist", stats)

        status, arranged = self._req("POST", "/api/items/auto-arrange", {"columns": 2})
        self.assertEqual(status, 200)
        self.assertGreaterEqual(arranged["count"], 4)

        status, settings = self._req("PATCH", "/api/settings", {"theme": "light", "snap_to_grid": False})
        self.assertEqual(status, 200)
        self.assertEqual(settings["theme"], "light")
        self.assertFalse(settings["snap_to_grid"])

        status, exported = self._req("GET", "/api/export")
        self.assertEqual(status, 200)
        self.assertEqual(exported["app"], "My-plane")

        status, imported = self._req(
            "POST",
            "/api/import",
            {"replace": False, "items": [{"title": "Imported Note", "content": "Hello!"}]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(imported["imported"], 1)

    def test_validation_errors(self) -> None:
        status, err = self._req("POST", "/api/items", {"title": "   "})
        self.assertEqual(status, 400)
        self.assertEqual(err["error"]["code"], "validation_error")

        status, err = self._req("POST", "/api/items", {"title": "Bad Color", "color": "neon"})
        self.assertEqual(status, 400)
        self.assertEqual(err["error"]["code"], "validation_error")

    def test_daily_tasks_crud_streaks_and_reset(self) -> None:
        # Starter daily tasks seeded
        status, data = self._req("GET", "/api/daily-tasks?date=2026-12-23")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(data["summary"]["total"], 5)
        self.assertEqual(len(data["week"]), 7)

        # Create a recurring task + a one-off task for a specific date
        status, rec = self._req(
            "POST",
            "/api/daily-tasks",
            {
                "title": "Drink 2L Water",
                "category": "health",
                "priority": "medium",
                "time_slot": "10:00",
                "repeat_daily": True,
                "date": "2026-12-23",
            },
        )
        self.assertEqual(status, 201)
        tid = rec["id"]
        self.assertFalse(rec["done"])

        # Complete on 2 consecutive days -> streak should be 2
        self._req("POST", f"/api/daily-tasks/{tid}/toggle", {"date": "2026-12-22", "done": True})
        status, done_day2 = self._req("POST", f"/api/daily-tasks/{tid}/toggle", {"date": "2026-12-23"})
        self.assertEqual(status, 200)
        self.assertTrue(done_day2["done"])
        self.assertEqual(done_day2["streak"], 2)

        # Create one-off task for 2026-12-23 (should not show on 2026-12-24)
        status, once = self._req(
            "POST",
            "/api/daily-tasks",
            {"title": "Submit report", "repeat_daily": False, "date": "2026-12-23"},
        )
        self.assertEqual(status, 201)
        _, next_day = self._req("GET", "/api/daily-tasks?date=2026-12-24")
        self.assertFalse(any(t["id"] == once["id"] for t in next_day["tasks"]))

        # Reset day clears completions for that date only
        status, reset = self._req("POST", "/api/daily-tasks/reset-day", {"date": "2026-12-23"})
        self.assertEqual(status, 200)
        self.assertEqual(reset["summary"]["done"], 0)

        # Update & delete
        status, updated = self._req("PATCH", f"/api/daily-tasks/{tid}", {"title": "Drink 3L Water"})
        self.assertEqual(status, 200)
        self.assertEqual(updated["title"], "Drink 3L Water")

        status, deleted = self._req("DELETE", f"/api/daily-tasks/{tid}")
        self.assertEqual(status, 200)
        self.assertTrue(deleted["deleted"])
        self._req("DELETE", f"/api/daily-tasks/{once['id']}")

        # Bad time slot -> 400
        status, bad = self._req("POST", "/api/daily-tasks", {"title": "Oops", "time_slot": "25:99"})
        self.assertEqual(status, 400)
        self.assertEqual(bad["error"]["code"], "validation_error")


if __name__ == "__main__":
    unittest.main()
