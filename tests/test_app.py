"""Unit and HTTP handler integration tests for the Fitness Tracker App."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import app
import db


class _InMemoryHandler(app.FitnessRequestHandler):
    """Instantiate FitnessRequestHandler against in-memory buffers without sockets."""

    def __init__(
        self,
        method: str,
        target: str,
        server_obj: SimpleNamespace,
        body: bytes = b"",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.command = method
        self.path = target
        self.request_version = "HTTP/1.1"
        self.server = server_obj  # type: ignore[assignment]
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.headers = {"Content-Length": str(len(body)), **(headers or {})}  # type: ignore[assignment]
        self.status_code: int | None = None
        self.response_headers: dict[str, str] = {}

    def send_response(self, code: int, message: str | None = None) -> None:  # noqa: ARG002
        self.status_code = int(code)

    def send_header(self, keyword: str, value: str) -> None:
        self.response_headers[keyword] = value

    def end_headers(self) -> None:
        return


class FitnessDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_fitness.db"
        db.init_db(self.db_path, seed_if_new=False)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_create_update_delete_activity(self) -> None:
        created = db.create_activity(
            {
                "activity_date": "2026-12-17",
                "category": "workout",
                "exercise_type": "Running",
                "duration_minutes": 32,
                "calories": 310,
                "steps": 4200,
                "notes": "Morning run",
            },
            db_path=self.db_path,
        )
        self.assertEqual(created["exercise_type"], "Running")
        self.assertEqual(created["calories"], 310)

        items = db.list_activities(db_path=self.db_path)
        self.assertEqual(len(items), 1)

        updated = db.update_activity(
            created["id"],
            {
                "activity_date": "2026-12-17",
                "category": "workout",
                "exercise_type": "Cycling",
                "duration_minutes": 45,
                "calories": 400,
                "steps": 0,
                "notes": "Updated to cycling",
            },
            db_path=self.db_path,
        )
        self.assertIsNotNone(updated)
        self.assertEqual(updated["exercise_type"], "Cycling")
        self.assertEqual(updated["calories"], 400)

        self.assertTrue(db.delete_activity(created["id"], db_path=self.db_path))
        self.assertFalse(db.delete_activity(created["id"], db_path=self.db_path))
        self.assertEqual(db.list_activities(db_path=self.db_path), [])

    def test_validation_rejects_empty_and_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            db.create_activity(
                {
                    "activity_date": "2026-12-17",
                    "category": "workout",
                    "exercise_type": "Yoga",
                    "duration_minutes": 0,
                    "calories": 0,
                    "steps": 0,
                },
                db_path=self.db_path,
            )

        with self.assertRaises(ValueError):
            db.create_activity(
                {
                    "activity_date": "17-12-2026",
                    "category": "steps",
                    "steps": 5000,
                },
                db_path=self.db_path,
            )

        with self.assertRaises(ValueError):
            db.create_activity(
                {
                    "activity_date": "2026-12-17",
                    "category": "invalid",
                    "steps": 1000,
                },
                db_path=self.db_path,
            )

    def test_dashboard_daily_and_weekly_summary(self) -> None:
        target = date(2026, 12, 17)
        db.create_activity(
            {
                "activity_date": target.isoformat(),
                "category": "steps",
                "exercise_type": "Daily Steps",
                "steps": 8000,
                "calories": 280,
            },
            db_path=self.db_path,
        )
        db.create_activity(
            {
                "activity_date": target.isoformat(),
                "category": "workout",
                "exercise_type": "HIIT",
                "duration_minutes": 25,
                "calories": 270,
                "steps": 1000,
            },
            db_path=self.db_path,
        )
        db.create_activity(
            {
                "activity_date": (target - timedelta(days=3)).isoformat(),
                "category": "workout",
                "exercise_type": "Running",
                "duration_minutes": 30,
                "calories": 300,
                "steps": 3500,
            },
            db_path=self.db_path,
        )
        # Outside 7-day window (8 days prior) should not be counted
        db.create_activity(
            {
                "activity_date": (target - timedelta(days=8)).isoformat(),
                "category": "steps",
                "steps": 9999,
                "calories": 500,
            },
            db_path=self.db_path,
        )

        summary = db.get_dashboard_summary(selected_date=target.isoformat(), db_path=self.db_path)
        self.assertEqual(summary["daily"]["steps"], 9000)
        self.assertEqual(summary["daily"]["calories"], 550)
        self.assertEqual(summary["daily"]["duration_minutes"], 25)
        self.assertEqual(summary["daily"]["workouts_count"], 1)

        self.assertEqual(summary["weekly"]["total_steps"], 12500)
        self.assertEqual(summary["weekly"]["total_calories"], 850)
        self.assertEqual(summary["weekly"]["total_minutes"], 55)
        self.assertEqual(summary["weekly"]["workouts_count"], 2)
        self.assertEqual(len(summary["weekly"]["days"]), 7)
        self.assertEqual(len(summary["breakdown"]), 2)


class FitnessHTTPHandlerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "http_test.db"
        db.init_db(self.db_path, seed_if_new=True)
        self.server_obj = SimpleNamespace(db_path=self.db_path, static_dir=app.STATIC_DIR)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def _dispatch(self, method: str, path: str, payload: dict | None = None) -> tuple[int, bytes]:
        body = json.dumps(payload).encode("utf-8") if payload is not None else b""
        handler = _InMemoryHandler(method, path, self.server_obj, body=body)
        getattr(handler, f"do_{method}")()
        assert handler.status_code is not None
        return handler.status_code, handler.wfile.getvalue()

    def _request_json(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
        status, raw = self._dispatch(method, path, payload=payload)
        return status, json.loads(raw.decode("utf-8"))

    def test_static_and_api_crud_lifecycle(self) -> None:
        status, html_bytes = self._dispatch("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("PulseTrack", html_bytes.decode("utf-8"))

        status, css_bytes = self._dispatch("GET", "/styles.css")
        self.assertEqual(status, 200)
        self.assertIn(".kpi-card", css_bytes.decode("utf-8"))

        status, health = self._request_json("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")

        status, dash = self._request_json("GET", "/api/dashboard")
        self.assertEqual(status, 200)
        self.assertEqual(len(dash["weekly"]["days"]), 7)
        self.assertGreater(len(dash["recent_activities"]), 0)

        status, created = self._request_json(
            "POST",
            "/api/activities",
            payload={
                "activity_date": date.today().isoformat(),
                "category": "workout",
                "exercise_type": "Swimming",
                "duration_minutes": 40,
                "calories": 360,
                "steps": 0,
                "notes": "Laps at pool",
            },
        )
        self.assertEqual(status, 201)
        new_id = created["activity"]["id"]

        status, updated = self._request_json(
            "PUT",
            f"/api/activities/{new_id}",
            payload={
                "activity_date": date.today().isoformat(),
                "category": "workout",
                "exercise_type": "Swimming",
                "duration_minutes": 50,
                "calories": 440,
                "steps": 0,
                "notes": "Extended session",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["activity"]["duration_minutes"], 50)

        status, goals = self._request_json(
            "PUT",
            "/api/goals",
            payload={"daily_steps_goal": 12000, "daily_calories_goal": 750},
        )
        self.assertEqual(status, 200)
        self.assertEqual(goals["goals"]["daily_steps_goal"], 12000)
        self.assertEqual(goals["goals"]["daily_calories_goal"], 750)

        status, deleted = self._request_json("DELETE", f"/api/activities/{new_id}")
        self.assertEqual(status, 200)
        self.assertTrue(deleted["deleted"])

        status, not_found = self._request_json("DELETE", f"/api/activities/{new_id}")
        self.assertEqual(status, 404)
        self.assertIn("error", not_found)


if __name__ == "__main__":
    unittest.main()
