"""HTTP REST API dispatcher and static SPA server for My-plane."""

from __future__ import annotations

import json
import mimetypes
import re
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .config import APP_NAME, APP_VERSION, DEFAULT_HOST, DEFAULT_PORT, FRONTEND_DIR, MAX_BODY_BYTES
from .db import init_db, utc_now_iso
from .repository import NotFoundError, planeRepository, ValidationError

START_TIME = time.monotonic()

# Ensure clean MIME types across Windows Python installs
mimetypes.add_type("text/html; charset=utf-8", ".html")
mimetypes.add_type("text/javascript; charset=utf-8", ".js")
mimetypes.add_type("text/javascript; charset=utf-8", ".mjs")
mimetypes.add_type("text/css; charset=utf-8", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/json; charset=utf-8", ".json")


class APIHandler(BaseHTTPRequestHandler):
    """Handles /api/* REST requests and serves the static My-plane frontend."""

    repo: planeRepository
    frontend_dir: Path = FRONTEND_DIR

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output crisp and readable
        print(f"[{self.log_date_time_string()}] {format % args}")

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept")

    def _send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_cors_headers()
        self.end_headers()
        self._safe_write(body)

    def _safe_write(self, data: bytes) -> None:
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def _send_error_json(self, status: int, code: str, message: str) -> None:
        self._send_json(status, {"error": {"code": code, "message": message}})

    def _read_json(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValidationError("Invalid Content-Length header.") from exc
        if length == 0:
            return {}
        if length > MAX_BODY_BYTES:
            raise ValidationError(f"Request body exceeds limit ({MAX_BODY_BYTES} bytes).")
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Request body must be valid UTF-8 JSON.") from exc
        if not isinstance(parsed, dict):
            raise ValidationError("Request body must be a JSON object.")
        return parsed

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def do_PATCH(self) -> None:  # noqa: N802
        self._handle("PATCH")

    def do_PUT(self) -> None:  # noqa: N802
        self._handle("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle("DELETE")

    def _handle(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path).rstrip("/") or "/"
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        if path == "/api" or path.startswith("/api/"):
            try:
                self._route_api(method, path, query)
            except ValidationError as exc:
                self._send_error_json(HTTPStatus.BAD_REQUEST, "validation_error", str(exc))
            except NotFoundError as exc:
                self._send_error_json(HTTPStatus.NOT_FOUND, "not_found", str(exc))
            except Exception as exc:  # pragma: no cover - safety net
                print(f"API error on {method} {path}: {exc}")
                self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, "server_error", "Internal server error.")
            return

        if method != "GET":
            self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", "Only GET is allowed for static files.")
            return
        self._serve_static(path)

    def _parse_optional_bool(self, val: str | None) -> bool | None:
        if val is None or val == "":
            return None
        lower = val.strip().lower()
        if lower in ("all", "any"):
            return None
        if lower in ("1", "true", "yes"):
            return True
        if lower in ("0", "false", "no"):
            return False
        raise ValidationError(f"Invalid boolean query value '{val}'.")

    def _route_api(self, method: str, path: str, query: dict[str, str]) -> None:
        # Health & API index
        if path == "/api" or path == "/api/health":
            if method != "GET":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "app": APP_NAME,
                    "version": APP_VERSION,
                    "uptime_seconds": round(time.monotonic() - START_TIME, 2),
                    "timestamp": utc_now_iso(),
                    "endpoints": [
                        "GET /api/health",
                        "GET /api/items",
                        "POST /api/items",
                        "GET /api/items/:id",
                        "PATCH /api/items/:id",
                        "DELETE /api/items/:id",
                        "PATCH /api/items/:id/position",
                        "POST /api/items/auto-arrange",
                        "POST /api/items/:id/duplicate",
                        "POST /api/items/:id/checklist",
                        "PATCH /api/items/:id/checklist/:entryId",
                        "DELETE /api/items/:id/checklist/:entryId",
                        "POST /api/items/:id/counter",
                        "GET /api/daily-tasks",
                        "POST /api/daily-tasks",
                        "GET /api/daily-tasks/:id",
                        "PATCH /api/daily-tasks/:id",
                        "POST /api/daily-tasks/:id/toggle",
                        "DELETE /api/daily-tasks/:id",
                        "POST /api/daily-tasks/reset-day",
                        "GET /api/tags",
                        "GET /api/stats",
                        "GET /api/settings",
                        "PATCH /api/settings",
                        "GET /api/export",
                        "POST /api/import",
                    ],
                },
            )
            return

        # Auto-arrange canvas
        if path == "/api/items/auto-arrange":
            if method != "POST":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            body = self._read_json()
            cols = int(body.get("columns", 3)) if body.get("columns") is not None else 3
            items = self.repo.auto_arrange(columns=cols)
            self._send_json(HTTPStatus.OK, {"items": items, "count": len(items)})
            return

        # Items collection
        if path == "/api/items":
            if method == "GET":
                archived_param = query.get("archived", "false")
                archived = None if archived_param.lower() in ("all", "any") else self._parse_optional_bool(archived_param)
                items = self.repo.list_items(
                    q=query.get("q"),
                    item_type=query.get("type"),
                    status=query.get("status"),
                    priority=query.get("priority"),
                    color=query.get("color"),
                    tag=query.get("tag"),
                    pinned=self._parse_optional_bool(query.get("pinned")),
                    archived=archived,
                    sort=query.get("sort", "updated"),
                )
                self._send_json(HTTPStatus.OK, {"items": items, "count": len(items)})
                return
            if method == "POST":
                created = self.repo.create_item(self._read_json())
                self._send_json(HTTPStatus.CREATED, created)
                return
            self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
            return

        # Nested item sub-routes
        m = re.match(r"^/api/items/([^/]+)/checklist/([^/]+)$", path)
        if m:
            item_id, entry_id = m.group(1), m.group(2)
            if method in ("PATCH", "PUT"):
                self._send_json(HTTPStatus.OK, self.repo.update_checklist_entry(item_id, entry_id, self._read_json()))
                return
            if method == "DELETE":
                self._send_json(HTTPStatus.OK, self.repo.delete_checklist_entry(item_id, entry_id))
                return
            self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
            return

        m = re.match(r"^/api/items/([^/]+)/checklist$", path)
        if m:
            if method != "POST":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(HTTPStatus.CREATED, self.repo.add_checklist_entry(m.group(1), self._read_json()))
            return

        m = re.match(r"^/api/items/([^/]+)/position$", path)
        if m:
            if method not in ("PATCH", "PUT", "POST"):
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(HTTPStatus.OK, self.repo.update_position(m.group(1), self._read_json()))
            return

        m = re.match(r"^/api/items/([^/]+)/duplicate$", path)
        if m:
            if method != "POST":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(HTTPStatus.CREATED, self.repo.duplicate_item(m.group(1)))
            return

        m = re.match(r"^/api/items/([^/]+)/counter$", path)
        if m:
            if method not in ("POST", "PATCH"):
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(HTTPStatus.OK, self.repo.adjust_counter(m.group(1), self._read_json()))
            return

        # Single item resource
        m = re.match(r"^/api/items/([^/]+)$", path)
        if m:
            item_id = m.group(1)
            if method == "GET":
                self._send_json(HTTPStatus.OK, self.repo.get_item(item_id))
                return
            if method in ("PATCH", "PUT"):
                self._send_json(HTTPStatus.OK, self.repo.update_item(item_id, self._read_json()))
                return
            if method == "DELETE":
                self._send_json(HTTPStatus.OK, self.repo.delete_item(item_id))
                return
            self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
            return

        # Daily Tasks routes
        if path == "/api/daily-tasks/reset-day":
            if method != "POST":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            body = self._read_json()
            self._send_json(HTTPStatus.OK, self.repo.reset_daily_date(body.get("date")))
            return

        if path == "/api/daily-tasks":
            if method == "GET":
                data = self.repo.list_daily_tasks(
                    date_str=query.get("date"),
                    category=query.get("category"),
                    status=query.get("status"),
                    include_archived=bool(self._parse_optional_bool(query.get("archived"))),
                )
                self._send_json(HTTPStatus.OK, data)
                return
            if method == "POST":
                created = self.repo.create_daily_task(self._read_json())
                self._send_json(HTTPStatus.CREATED, created)
                return
            self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
            return

        m = re.match(r"^/api/daily-tasks/([^/]+)/toggle$", path)
        if m:
            if method not in ("POST", "PATCH"):
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(HTTPStatus.OK, self.repo.toggle_daily_task(m.group(1), self._read_json()))
            return

        m = re.match(r"^/api/daily-tasks/([^/]+)$", path)
        if m:
            task_id = m.group(1)
            if method == "GET":
                self._send_json(HTTPStatus.OK, self.repo.get_daily_task(task_id, date_str=query.get("date")))
                return
            if method in ("PATCH", "PUT"):
                self._send_json(HTTPStatus.OK, self.repo.update_daily_task(task_id, self._read_json()))
                return
            if method == "DELETE":
                self._send_json(HTTPStatus.OK, self.repo.delete_daily_task(task_id))
                return
            self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
            return

        # Tags, stats, settings, export/import
        if path == "/api/tags":
            if method != "GET":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            tags = self.repo.list_tags()
            self._send_json(HTTPStatus.OK, {"tags": tags, "count": len(tags)})
            return

        if path == "/api/stats":
            if method != "GET":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(HTTPStatus.OK, self.repo.get_stats())
            return

        if path == "/api/settings":
            if method == "GET":
                self._send_json(HTTPStatus.OK, self.repo.get_settings())
                return
            if method in ("PATCH", "PUT"):
                self._send_json(HTTPStatus.OK, self.repo.update_settings(self._read_json()))
                return
            self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
            return

        if path == "/api/export":
            if method != "GET":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(HTTPStatus.OK, self.repo.export_workspace())
            return

        if path == "/api/import":
            if method != "POST":
                self._send_error_json(HTTPStatus.METHOD_NOT_ALLOWED, "method_not_allowed", f"{method} not allowed.")
                return
            self._send_json(HTTPStatus.OK, self.repo.import_workspace(self._read_json()))
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "not_found", f"Endpoint '{path}' does not exist.")

    def _serve_static(self, req_path: str) -> None:
        base = self.frontend_dir.resolve()
        rel = "index.html" if req_path == "/" else req_path.lstrip("/")
        candidate = (base / rel).resolve()

        # Prevent path traversal outside frontend directory
        if not str(candidate).startswith(str(base)):
            self._send_error_json(HTTPStatus.FORBIDDEN, "forbidden", "Access denied.")
            return

        if not candidate.is_file():
            # SPA fallback for clean client-side navigation routes
            if "." not in Path(rel).name:
                candidate = base / "index.html"
            else:
                self._send_error_json(HTTPStatus.NOT_FOUND, "not_found", "Static file not found.")
                return

        mime, _ = mimetypes.guess_type(str(candidate))
        content = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self._safe_write(content)


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    db_path: Path | None = None,
    seed: bool = True,
) -> ThreadingHTTPServer:
    """Initialize SQLite storage and create a configured ThreadingHTTPServer."""
    init_db(db_path=db_path, seed=seed)
    repo = planeRepository(db_path=db_path)

    class BoundHandler(APIHandler):
        pass

    BoundHandler.repo = repo
    BoundHandler.frontend_dir = FRONTEND_DIR
    return ThreadingHTTPServer((host, port), BoundHandler)


def run_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    """Start the My-plane backend API and frontend server."""
    try:
        server = create_server(host=host, port=port)
    except OSError as exc:
        print(f"Could not bind http://{host}:{port} ({exc}).")
        print(f"If My-plane is already running, open http://{host}:{port} in your browser.")
        print(f"Otherwise run with another port, e.g.: python run.py --port {port + 1}")
        raise SystemExit(1) from exc
    actual_host, actual_port = server.server_address[:2]
    print("=" * 56)
    print(f"  {APP_NAME} v{APP_VERSION} is cleared for takeoff!")
    print(f"  App URL : http://{actual_host}:{actual_port}")
    print(f"  API URL : http://{actual_host}:{actual_port}/api/health")
    print("=" * 56)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nLanding My-plane server gracefully...")
    finally:
        server.server_close()
