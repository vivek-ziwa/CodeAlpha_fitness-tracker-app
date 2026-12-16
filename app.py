"""HTTP server and JSON API for the Fitness Tracker App."""

from __future__ import annotations

import json
import mimetypes
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import db

STATIC_DIR = Path(__file__).resolve().parent / "static"
ACTIVITY_ID_RE = re.compile(r"^/api/activities/(\d+)$")


class FitnessHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying the target SQLite database path."""

    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        db_path: Path | str = db.DEFAULT_DB_PATH,
        static_dir: Path = STATIC_DIR,
    ) -> None:
        self.db_path = Path(db_path)
        self.static_dir = Path(static_dir)
        super().__init__(server_address, FitnessRequestHandler)


class FitnessRequestHandler(BaseHTTPRequestHandler):
    """REST API and static file handler for the Fitness Tracker App."""

    server: FitnessHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep terminal output clean during tests and normal usage unless overridden.
        return

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length_header = self.headers.get("Content-Length", "0")
        try:
            length = int(length_header)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header.") from exc
        if length <= 0:
            raise ValueError("Request body is required.")
        if length > 1_048_576:
            raise ValueError("Request body too large.")
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Malformed JSON payload.") from exc
        if not isinstance(parsed, dict):
            raise ValueError("JSON payload must be an object.")
        return parsed

    def _serve_static(self, req_path: str) -> None:
        rel_path = "index.html" if req_path in ("", "/") else req_path.lstrip("/")
        if rel_path.startswith("static/"):
            rel_path = rel_path[len("static/") :]
        target = (self.server.static_dir / rel_path).resolve()
        static_root = self.server.static_dir.resolve()
        if not str(target).startswith(str(static_root)) or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Resource not found."})
            return

        content_type, _ = mimetypes.guess_type(str(target))
        if not content_type:
            content_type = "application/octet-stream"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8" if content_type.startswith("text/") or content_type == "application/javascript" else content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        try:
            if path == "/api/health":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
                return

            if path == "/api/dashboard":
                selected_date = query.get("date", [None])[0]
                summary = db.get_dashboard_summary(selected_date=selected_date, db_path=self.server.db_path)
                self._send_json(HTTPStatus.OK, summary)
                return

            if path == "/api/activities":
                items = db.list_activities(
                    db_path=self.server.db_path,
                    activity_date=query.get("date", [None])[0],
                    category=query.get("category", [None])[0],
                    search=query.get("search", [None])[0],
                    limit=int(query.get("limit", ["100"])[0]),
                )
                self._send_json(HTTPStatus.OK, {"activities": items})
                return

            if path == "/api/goals":
                self._send_json(HTTPStatus.OK, {"goals": db.get_goals(db_path=self.server.db_path)})
                return

            if path.startswith("/api/"):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
                return

            self._serve_static(path)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive fallback
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Server error: {exc}"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            if path == "/api/activities":
                payload = self._read_json_body()
                created = db.create_activity(payload, db_path=self.server.db_path)
                self._send_json(HTTPStatus.CREATED, {"activity": created})
                return

            if path == "/api/seed":
                inserted = db.seed_sample_data(db_path=self.server.db_path)
                self._send_json(HTTPStatus.OK, {"inserted": inserted})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive fallback
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Server error: {exc}"})

    def do_PUT(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            match = ACTIVITY_ID_RE.match(path)
            if match:
                activity_id = int(match.group(1))
                payload = self._read_json_body()
                updated = db.update_activity(activity_id, payload, db_path=self.server.db_path)
                if updated is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Activity not found."})
                    return
                self._send_json(HTTPStatus.OK, {"activity": updated})
                return

            if path == "/api/goals":
                payload = self._read_json_body()
                goals = db.update_goals(payload, db_path=self.server.db_path)
                self._send_json(HTTPStatus.OK, {"goals": goals})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive fallback
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Server error: {exc}"})

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            match = ACTIVITY_ID_RE.match(path)
            if match:
                activity_id = int(match.group(1))
                deleted = db.delete_activity(activity_id, db_path=self.server.db_path)
                if not deleted:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Activity not found."})
                    return
                self._send_json(HTTPStatus.OK, {"deleted": True, "id": activity_id})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "API endpoint not found."})
        except Exception as exc:  # pragma: no cover - defensive fallback
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Server error: {exc}"})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    db_path: Path | str = db.DEFAULT_DB_PATH,
    seed_if_new: bool = True,
) -> FitnessHTTPServer:
    """Initialize SQLite storage and instantiate the HTTP server."""
    db.init_db(db_path=db_path, seed_if_new=seed_if_new)
    return FitnessHTTPServer((host, port), db_path=db_path)


def main() -> None:
    """Run the Fitness Tracker web server on localhost:8000."""
    host = "127.0.0.1"
    port = 8000
    server = create_server(host=host, port=port)
    print(f"Fitness Tracker App running at http://{host}:{port}")
    print(f"SQLite database stored at {server.db_path}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
