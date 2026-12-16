"""SQLite storage layer for the Fitness Tracker App."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "fitness.db"

VALID_CATEGORIES = {"workout", "steps"}


@contextmanager
def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with row dictionary access and close it on exit."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: Path | str = DEFAULT_DB_PATH, seed_if_new: bool = True) -> None:
    """Create database tables, default goals, and optional initial sample data."""
    db_file = Path(db_path)
    is_new_db = not db_file.exists()

    with get_connection(db_file) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                activity_date TEXT NOT NULL,
                category TEXT NOT NULL CHECK (category IN ('workout', 'steps')),
                exercise_type TEXT NOT NULL,
                steps INTEGER NOT NULL DEFAULT 0 CHECK (steps >= 0),
                duration_minutes INTEGER NOT NULL DEFAULT 0 CHECK (duration_minutes >= 0),
                calories INTEGER NOT NULL DEFAULT 0 CHECK (calories >= 0),
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                daily_steps_goal INTEGER NOT NULL DEFAULT 10000 CHECK (daily_steps_goal > 0),
                daily_calories_goal INTEGER NOT NULL DEFAULT 600 CHECK (daily_calories_goal > 0),
                daily_minutes_goal INTEGER NOT NULL DEFAULT 45 CHECK (daily_minutes_goal > 0),
                weekly_workouts_goal INTEGER NOT NULL DEFAULT 5 CHECK (weekly_workouts_goal > 0)
            )
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO goals (
                id, daily_steps_goal, daily_calories_goal, daily_minutes_goal, weekly_workouts_goal
            ) VALUES (1, 10000, 600, 45, 5)
            """
        )
        conn.commit()

    if is_new_db and seed_if_new:
        seed_sample_data(db_file)


def seed_sample_data(db_path: Path | str = DEFAULT_DB_PATH, reference_date: date | None = None) -> int:
    """Insert 7 days of realistic sample activities if the table is currently empty."""
    ref = reference_date or date.today()
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT COUNT(*) FROM activities").fetchone()[0]
        if existing > 0:
            return 0

        samples = [
            (ref - timedelta(days=6), "steps", "Daily Steps", 7420, 0, 260, "Morning & evening walks"),
            (ref - timedelta(days=6), "workout", "Running", 3200, 28, 290, "Easy neighborhood pace"),
            (ref - timedelta(days=5), "steps", "Daily Steps", 9150, 0, 320, "Commute + lunch walk"),
            (ref - timedelta(days=5), "workout", "Strength Training", 0, 45, 240, "Upper body & core"),
            (ref - timedelta(days=4), "steps", "Daily Steps", 6300, 0, 220, "Active recovery day"),
            (ref - timedelta(days=4), "workout", "Yoga", 0, 35, 130, "Evening mobility flow"),
            (ref - timedelta(days=3), "steps", "Daily Steps", 10450, 0, 370, "Hit 10k target"),
            (ref - timedelta(days=3), "workout", "Cycling", 0, 40, 350, "Stationary intervals"),
            (ref - timedelta(days=2), "steps", "Daily Steps", 8200, 0, 285, "Errands on foot"),
            (ref - timedelta(days=2), "workout", "HIIT", 1100, 25, 275, "Circuit session"),
            (ref - timedelta(days=1), "steps", "Daily Steps", 11200, 0, 395, "Long park walk"),
            (ref - timedelta(days=1), "workout", "Running", 4100, 34, 340, "5K tempo run"),
            (ref, "steps", "Daily Steps", 6850, 0, 240, "Morning walk so far"),
            (ref, "workout", "Strength Training", 0, 35, 210, "Full-body dumbbells"),
        ]

        conn.executemany(
            """
            INSERT INTO activities (
                activity_date, category, exercise_type, steps, duration_minutes, calories, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (d.isoformat(), cat, ex_type, steps, mins, cals, notes)
                for d, cat, ex_type, steps, mins, cals, notes in samples
            ],
        )
        conn.commit()
        return len(samples)


def validate_date_str(value: str | None, default_today: bool = True) -> str:
    """Validate an ISO YYYY-MM-DD date string."""
    if not value:
        if default_today:
            return date.today().isoformat()
        raise ValueError("activity_date is required (YYYY-MM-DD).")
    try:
        parsed = datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Date must be in YYYY-MM-DD format.") from exc
    return parsed.isoformat()


def _parse_non_negative_int(value: Any, field_name: str, default: int = 0, minimum: int = 0) -> int:
    if value is None or value == "":
        if minimum > 0 and default < minimum:
            raise ValueError(f"{field_name} must be at least {minimum}.")
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be an integer.") from exc
    if parsed < minimum:
        raise ValueError(f"{field_name} must be at least {minimum}.")
    return parsed


def _normalize_activity_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    activity_date = validate_date_str(payload.get("activity_date"))
    category = str(payload.get("category") or "workout").strip().lower()
    if category not in VALID_CATEGORIES:
        raise ValueError("category must be 'workout' or 'steps'.")

    exercise_type = str(payload.get("exercise_type") or "").strip()
    if not exercise_type:
        exercise_type = "Daily Steps" if category == "steps" else "Workout"
    if len(exercise_type) > 60:
        raise ValueError("exercise_type must be 60 characters or fewer.")

    steps = _parse_non_negative_int(payload.get("steps"), "steps", default=0)
    duration_minutes = _parse_non_negative_int(payload.get("duration_minutes"), "duration_minutes", default=0)
    calories = _parse_non_negative_int(payload.get("calories"), "calories", default=0)
    notes = str(payload.get("notes") or "").strip()[:300]

    if steps == 0 and duration_minutes == 0 and calories == 0:
        raise ValueError("Enter at least one non-zero value for steps, workout time, or calories.")

    return {
        "activity_date": activity_date,
        "category": category,
        "exercise_type": exercise_type,
        "steps": steps,
        "duration_minutes": duration_minutes,
        "calories": calories,
        "notes": notes,
    }


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def create_activity(payload: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Insert a validated activity record and return the created row."""
    data = _normalize_activity_payload(payload)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO activities (
                activity_date, category, exercise_type, steps, duration_minutes, calories, notes
            ) VALUES (:activity_date, :category, :exercise_type, :steps, :duration_minutes, :calories, :notes)
            """,
            data,
        )
        conn.commit()
        row = conn.execute("SELECT * FROM activities WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _row_to_dict(row)


def update_activity(
    activity_id: int,
    payload: dict[str, Any],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any] | None:
    """Update an existing activity record by id, returning None if not found."""
    data = _normalize_activity_payload(payload)
    data["id"] = activity_id
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT id FROM activities WHERE id = ?", (activity_id,)).fetchone()
        if existing is None:
            return None
        conn.execute(
            """
            UPDATE activities
            SET activity_date = :activity_date,
                category = :category,
                exercise_type = :exercise_type,
                steps = :steps,
                duration_minutes = :duration_minutes,
                calories = :calories,
                notes = :notes
            WHERE id = :id
            """,
            data,
        )
        conn.commit()
        row = conn.execute("SELECT * FROM activities WHERE id = ?", (activity_id,)).fetchone()
    return _row_to_dict(row)


def delete_activity(activity_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    """Delete an activity record by id. Returns True if a row was deleted."""
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM activities WHERE id = ?", (activity_id,))
        conn.commit()
        return cursor.rowcount > 0


def list_activities(
    db_path: Path | str = DEFAULT_DB_PATH,
    activity_date: str | None = None,
    category: str | None = None,
    search: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return filtered activities ordered newest first."""
    clauses: list[str] = []
    params: list[Any] = []

    if activity_date:
        clauses.append("activity_date = ?")
        params.append(validate_date_str(activity_date, default_today=False))
    if category:
        cat = category.strip().lower()
        if cat not in VALID_CATEGORIES:
            raise ValueError("category filter must be 'workout' or 'steps'.")
        clauses.append("category = ?")
        params.append(cat)
    if search:
        term = f"%{search.strip()}%"
        clauses.append("(exercise_type LIKE ? OR notes LIKE ?)")
        params.extend([term, term])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    safe_limit = max(1, min(int(limit), 500))
    params.append(safe_limit)

    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM activities
            {where_sql}
            ORDER BY activity_date DESC, id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_goals(db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, int]:
    """Return current daily and weekly fitness targets."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM goals WHERE id = 1").fetchone()
    return {
        "daily_steps_goal": int(row["daily_steps_goal"]),
        "daily_calories_goal": int(row["daily_calories_goal"]),
        "daily_minutes_goal": int(row["daily_minutes_goal"]),
        "weekly_workouts_goal": int(row["weekly_workouts_goal"]),
    }


def update_goals(payload: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, int]:
    """Update daily and weekly fitness targets."""
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")
    current = get_goals(db_path)
    updated = {
        "daily_steps_goal": _parse_non_negative_int(
            payload.get("daily_steps_goal", current["daily_steps_goal"]),
            "daily_steps_goal",
            minimum=100,
        ),
        "daily_calories_goal": _parse_non_negative_int(
            payload.get("daily_calories_goal", current["daily_calories_goal"]),
            "daily_calories_goal",
            minimum=50,
        ),
        "daily_minutes_goal": _parse_non_negative_int(
            payload.get("daily_minutes_goal", current["daily_minutes_goal"]),
            "daily_minutes_goal",
            minimum=5,
        ),
        "weekly_workouts_goal": _parse_non_negative_int(
            payload.get("weekly_workouts_goal", current["weekly_workouts_goal"]),
            "weekly_workouts_goal",
            minimum=1,
        ),
    }
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE goals
            SET daily_steps_goal = :daily_steps_goal,
                daily_calories_goal = :daily_calories_goal,
                daily_minutes_goal = :daily_minutes_goal,
                weekly_workouts_goal = :weekly_workouts_goal
            WHERE id = 1
            """,
            updated,
        )
        conn.commit()
    return updated


def get_dashboard_summary(
    selected_date: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Compute daily totals, 7-day rolling progress, exercise breakdown, and goals."""
    target_iso = validate_date_str(selected_date)
    target_day = datetime.strptime(target_iso, "%Y-%m-%d").date()
    start_day = target_day - timedelta(days=6)
    start_iso = start_day.isoformat()

    goals = get_goals(db_path)

    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT activity_date, category, exercise_type, steps, duration_minutes, calories
            FROM activities
            WHERE activity_date BETWEEN ? AND ?
            """,
            (start_iso, target_iso),
        ).fetchall()

        recent_rows = conn.execute(
            """
            SELECT * FROM activities
            ORDER BY activity_date DESC, id DESC
            LIMIT 25
            """
        ).fetchall()

    days_map: dict[str, dict[str, Any]] = {}
    for offset in range(7):
        day_obj = start_day + timedelta(days=offset)
        iso = day_obj.isoformat()
        days_map[iso] = {
            "date": iso,
            "label": day_obj.strftime("%a"),
            "short_date": day_obj.strftime("%b %d").replace(" 0", " "),
            "steps": 0,
            "calories": 0,
            "duration_minutes": 0,
            "workouts_count": 0,
        }

    breakdown_map: dict[str, dict[str, Any]] = {}
    for row in rows:
        day_entry = days_map.get(row["activity_date"])
        if day_entry is None:
            continue
        day_entry["steps"] += int(row["steps"])
        day_entry["calories"] += int(row["calories"])
        day_entry["duration_minutes"] += int(row["duration_minutes"])
        if row["category"] == "workout":
            day_entry["workouts_count"] += 1
            ex = row["exercise_type"]
            bucket = breakdown_map.setdefault(
                ex,
                {"exercise_type": ex, "count": 0, "calories": 0, "duration_minutes": 0},
            )
            bucket["count"] += 1
            bucket["calories"] += int(row["calories"])
            bucket["duration_minutes"] += int(row["duration_minutes"])

    days_list = [days_map[(start_day + timedelta(days=i)).isoformat()] for i in range(7)]
    daily = days_map[target_iso]

    weekly = {
        "start_date": start_iso,
        "end_date": target_iso,
        "total_steps": sum(d["steps"] for d in days_list),
        "total_calories": sum(d["calories"] for d in days_list),
        "total_minutes": sum(d["duration_minutes"] for d in days_list),
        "workouts_count": sum(d["workouts_count"] for d in days_list),
        "avg_steps": round(sum(d["steps"] for d in days_list) / 7),
        "days": days_list,
    }

    breakdown = sorted(
        breakdown_map.values(),
        key=lambda item: (item["calories"], item["duration_minutes"], item["count"]),
        reverse=True,
    )

    return {
        "selected_date": target_iso,
        "daily": daily,
        "weekly": weekly,
        "breakdown": breakdown,
        "goals": goals,
        "recent_activities": [_row_to_dict(r) for r in recent_rows],
    }
