"""Data access and validation layer for My-plane."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import date as dt_date, timedelta
from pathlib import Path
from typing import Any

from .config import (
    VALID_COLORS,
    VALID_PRIORITIES,
    VALID_STATUSES,
    VALID_TASK_CATEGORIES,
    VALID_THEMES,
    VALID_TYPES,
)
from .db import get_connection, utc_now_iso


class ValidationError(ValueError):
    """Raised when client input fails validation."""


class NotFoundError(LookupError):
    """Raised when a requested resource does not exist."""


def _clean_tags(raw_tags: Any) -> list[str]:
    if raw_tags is None:
        return []
    if isinstance(raw_tags, str):
        parts = [p.strip() for p in raw_tags.split(",")]
    elif isinstance(raw_tags, list):
        parts = [str(p).strip() for p in raw_tags]
    else:
        raise ValidationError("tags must be a list of strings or comma-separated string.")
    cleaned: list[str] = []
    seen: set[str] = set()
    for part in parts:
        tag = re.sub(r"\s+", "-", part.lower()).lstrip("#")[:32]
        if tag and tag not in seen:
            seen.add(tag)
            cleaned.append(tag)
    return cleaned[:12]


def _validate_choice(value: Any, allowed: tuple[str, ...], field: str) -> str:
    text = str(value).strip().lower()
    if text not in allowed:
        raise ValidationError(f"Invalid {field} '{value}'. Allowed: {', '.join(allowed)}.")
    return text


def _validate_float(value: Any, field: str, default: float = 0.0, minimum: float = 0.0, maximum: float = 10000.0) -> float:
    if value is None:
        return default
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a number.") from exc
    return max(minimum, min(maximum, round(num, 2)))


def _validate_int(value: Any, field: str, default: int = 0, minimum: int = 0, maximum: int = 1_000_000) -> int:
    if value is None:
        return default
    try:
        num = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be an integer.") from exc
    return max(minimum, min(maximum, num))


def _bool_int(value: Any) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return 1 if value else 0
    if isinstance(value, str):
        return 1 if value.strip().lower() in ("1", "true", "yes", "on") else 0
    return 0


def _clean_due_date(value: Any) -> str | None:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        raise ValidationError("due_date must use YYYY-MM-DD format or be null.")
    return text


def _clean_date_str(value: Any, default_today: bool = True) -> str:
    if value is None or str(value).strip() == "":
        if default_today:
            return dt_date.today().isoformat()
        raise ValidationError("date is required in YYYY-MM-DD format.")
    text = str(value).strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        raise ValidationError("date must use YYYY-MM-DD format.")
    try:
        dt_date.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"Invalid calendar date '{text}'.") from exc
    return text


def _clean_time_slot(value: Any) -> str | None:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", text):
        raise ValidationError("time_slot must use HH:MM 24-hour format (e.g. 09:30).")
    return text


def _log_activity(conn: sqlite3.Connection, item_id: str | None, action: str, summary: str) -> None:
    conn.execute(
        "INSERT INTO activity_log (item_id, action, summary, created_at) VALUES (?, ?, ?, ?)",
        (item_id, action, summary[:240], utc_now_iso()),
    )


class planeRepository:
    """Repository wrapping all SQLite operations for My-plane."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path

    def _serialize_item(self, row: sqlite3.Row, checklist: list[dict[str, Any]]) -> dict[str, Any]:
        try:
            tags = json.loads(row["tags_json"]) if row["tags_json"] else []
        except json.JSONDecodeError:
            tags = []
        return {
            "id": row["id"],
            "title": row["title"],
            "content": row["content"],
            "item_type": row["item_type"],
            "status": row["status"],
            "priority": row["priority"],
            "color": row["color"],
            "tags": tags,
            "pinned": bool(row["pinned"]),
            "archived": bool(row["archived"]),
            "due_date": row["due_date"],
            "pos_x": row["pos_x"],
            "pos_y": row["pos_y"],
            "z_index": row["z_index"],
            "counter_value": row["counter_value"],
            "counter_target": row["counter_target"],
            "counter_unit": row["counter_unit"],
            "language": row["language"],
            "checklist": checklist,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _fetch_checklists(self, conn: sqlite3.Connection, item_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
        result: dict[str, list[dict[str, Any]]] = {iid: [] for iid in item_ids}
        if not item_ids:
            return result
        placeholders = ",".join("?" for _ in item_ids)
        rows = conn.execute(
            f"""
            SELECT id, item_id, text, done, position, created_at
            FROM checklist_items
            WHERE item_id IN ({placeholders})
            ORDER BY position ASC, created_at ASC
            """,
            item_ids,
        ).fetchall()
        for r in rows:
            result[r["item_id"]].append(
                {
                    "id": r["id"],
                    "text": r["text"],
                    "done": bool(r["done"]),
                    "position": r["position"],
                    "created_at": r["created_at"],
                }
            )
        return result

    def list_items(
        self,
        *,
        q: str | None = None,
        item_type: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        color: str | None = None,
        tag: str | None = None,
        pinned: bool | None = None,
        archived: bool | None = False,
        sort: str = "updated",
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        if archived is not None:
            clauses.append("archived = ?")
            params.append(1 if archived else 0)
        if pinned is not None:
            clauses.append("pinned = ?")
            params.append(1 if pinned else 0)
        if item_type:
            clauses.append("item_type = ?")
            params.append(_validate_choice(item_type, VALID_TYPES, "item_type"))
        if status:
            clauses.append("status = ?")
            params.append(_validate_choice(status, VALID_STATUSES, "status"))
        if priority:
            clauses.append("priority = ?")
            params.append(_validate_choice(priority, VALID_PRIORITIES, "priority"))
        if color:
            clauses.append("color = ?")
            params.append(_validate_choice(color, VALID_COLORS, "color"))
        if q:
            like = f"%{q.strip()}%"
            clauses.append("(title LIKE ? OR content LIKE ? OR tags_json LIKE ?)")
            params.extend([like, like, like])

        order_map = {
            "updated": "pinned DESC, updated_at DESC",
            "created": "pinned DESC, created_at DESC",
            "title": "pinned DESC, LOWER(title) ASC",
            "priority": "pinned DESC, CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, updated_at DESC",
            "canvas": "z_index ASC, created_at ASC",
        }
        order_sql = order_map.get(sort, order_map["updated"])
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with get_connection(self.db_path) as conn:
            rows = conn.execute(f"SELECT * FROM items {where_sql} ORDER BY {order_sql}", params).fetchall()
            checklists = self._fetch_checklists(conn, [r["id"] for r in rows])
            items = [self._serialize_item(r, checklists.get(r["id"], [])) for r in rows]

        if tag:
            normalized = tag.strip().lower().lstrip("#")
            items = [it for it in items if normalized in [t.lower() for t in it["tags"]]]

        return items

    def get_item(self, item_id: str) -> dict[str, Any]:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                raise NotFoundError(f"Item '{item_id}' not found.")
            checklists = self._fetch_checklists(conn, [row["id"]])
            return self._serialize_item(row, checklists.get(row["id"], []))

    def create_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")

        title = str(payload.get("title", "")).strip()
        if not title:
            raise ValidationError("title is required.")
        if len(title) > 160:
            raise ValidationError("title must be 160 characters or fewer.")

        content = str(payload.get("content", ""))
        if len(content) > 50_000:
            raise ValidationError("content is too large (max 50,000 characters).")

        item_type = _validate_choice(payload.get("item_type", "note"), VALID_TYPES, "item_type")
        status = _validate_choice(payload.get("status", "todo"), VALID_STATUSES, "status")
        priority = _validate_choice(payload.get("priority", "medium"), VALID_PRIORITIES, "priority")
        color = _validate_choice(payload.get("color", "sky"), VALID_COLORS, "color")
        tags = _clean_tags(payload.get("tags", []))
        pinned = _bool_int(payload.get("pinned", False))
        archived = _bool_int(payload.get("archived", False))
        due_date = _clean_due_date(payload.get("due_date"))
        counter_value = _validate_int(payload.get("counter_value", 0), "counter_value", 0, 0, 1_000_000)
        counter_target = _validate_int(payload.get("counter_target", 10), "counter_target", 10, 1, 1_000_000)
        counter_unit = str(payload.get("counter_unit", "pts")).strip()[:20] or "pts"
        language = str(payload.get("language", "text")).strip().lower()[:24] or "text"

        now = utc_now_iso()
        item_id = str(uuid.uuid4())

        with get_connection(self.db_path) as conn:
            max_z = conn.execute("SELECT COALESCE(MAX(z_index), 0) FROM items").fetchone()[0]
            count = conn.execute("SELECT COUNT(*) FROM items WHERE archived = 0").fetchone()[0]

            default_x = 40 + (count % 3) * 380
            default_y = 36 + (count // 3) * 290
            pos_x = _validate_float(payload.get("pos_x"), "pos_x", default_x, 0, 6000)
            pos_y = _validate_float(payload.get("pos_y"), "pos_y", default_y, 0, 6000)
            z_index = _validate_int(payload.get("z_index"), "z_index", int(max_z) + 1, 1, 1_000_000)

            conn.execute(
                """
                INSERT INTO items (
                    id, title, content, item_type, status, priority, color,
                    tags_json, pinned, archived, due_date, pos_x, pos_y, z_index,
                    counter_value, counter_target, counter_unit, language,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    title,
                    content,
                    item_type,
                    status,
                    priority,
                    color,
                    json.dumps(tags),
                    pinned,
                    archived,
                    due_date,
                    pos_x,
                    pos_y,
                    z_index,
                    counter_value,
                    counter_target,
                    counter_unit,
                    language,
                    now,
                    now,
                ),
            )

            raw_checklist = payload.get("checklist")
            if isinstance(raw_checklist, list):
                self._replace_checklist(conn, item_id, raw_checklist, now)

            _log_activity(conn, item_id, "create", f"Created {item_type}: {title}")
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            checklists = self._fetch_checklists(conn, [item_id])
            return self._serialize_item(row, checklists.get(item_id, []))

    def _replace_checklist(
        self, conn: sqlite3.Connection, item_id: str, raw_checklist: list[Any], now: str
    ) -> None:
        conn.execute("DELETE FROM checklist_items WHERE item_id = ?", (item_id,))
        position = 0
        for entry in raw_checklist[:100]:
            if isinstance(entry, str):
                text = entry.strip()
                done = 0
                cid = str(uuid.uuid4())
            elif isinstance(entry, dict):
                text = str(entry.get("text", "")).strip()
                done = _bool_int(entry.get("done", False))
                cid = str(entry.get("id") or uuid.uuid4())
            else:
                continue
            if not text:
                continue
            conn.execute(
                """
                INSERT INTO checklist_items (id, item_id, text, done, position, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (cid, item_id, text[:240], done, position, now),
            )
            position += 1

    def update_item(self, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")

        updates: dict[str, Any] = {}
        if "title" in payload:
            title = str(payload["title"]).strip()
            if not title:
                raise ValidationError("title cannot be empty.")
            if len(title) > 160:
                raise ValidationError("title must be 160 characters or fewer.")
            updates["title"] = title
        if "content" in payload:
            content = str(payload["content"])
            if len(content) > 50_000:
                raise ValidationError("content is too large (max 50,000 characters).")
            updates["content"] = content
        if "item_type" in payload:
            updates["item_type"] = _validate_choice(payload["item_type"], VALID_TYPES, "item_type")
        if "status" in payload:
            updates["status"] = _validate_choice(payload["status"], VALID_STATUSES, "status")
        if "priority" in payload:
            updates["priority"] = _validate_choice(payload["priority"], VALID_PRIORITIES, "priority")
        if "color" in payload:
            updates["color"] = _validate_choice(payload["color"], VALID_COLORS, "color")
        if "tags" in payload:
            updates["tags_json"] = json.dumps(_clean_tags(payload["tags"]))
        if "pinned" in payload:
            updates["pinned"] = _bool_int(payload["pinned"])
        if "archived" in payload:
            updates["archived"] = _bool_int(payload["archived"])
        if "due_date" in payload:
            updates["due_date"] = _clean_due_date(payload["due_date"])
        if "pos_x" in payload:
            updates["pos_x"] = _validate_float(payload["pos_x"], "pos_x", 0, 0, 6000)
        if "pos_y" in payload:
            updates["pos_y"] = _validate_float(payload["pos_y"], "pos_y", 0, 0, 6000)
        if "z_index" in payload:
            updates["z_index"] = _validate_int(payload["z_index"], "z_index", 1, 1, 1_000_000)
        if "counter_value" in payload:
            updates["counter_value"] = _validate_int(payload["counter_value"], "counter_value", 0, 0, 1_000_000)
        if "counter_target" in payload:
            updates["counter_target"] = _validate_int(payload["counter_target"], "counter_target", 10, 1, 1_000_000)
        if "counter_unit" in payload:
            updates["counter_unit"] = str(payload["counter_unit"]).strip()[:20] or "pts"
        if "language" in payload:
            updates["language"] = str(payload["language"]).strip().lower()[:24] or "text"

        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Item '{item_id}' not found.")

            updates["updated_at"] = now
            set_sql = ", ".join(f"{col} = ?" for col in updates.keys())
            conn.execute(f"UPDATE items SET {set_sql} WHERE id = ?", (*updates.values(), item_id))

            if "checklist" in payload and isinstance(payload["checklist"], list):
                self._replace_checklist(conn, item_id, payload["checklist"], now)

            if "title" in updates or "status" in updates or "archived" in updates:
                summary = f"Updated: {updates.get('title', existing['title'])}"
                if "status" in updates and updates["status"] != existing["status"]:
                    summary = f"Moved '{existing['title']}' to {updates['status']}"
                elif "archived" in updates and updates["archived"] != existing["archived"]:
                    verb = "Archived" if updates["archived"] else "Restored"
                    summary = f"{verb}: {existing['title']}"
                _log_activity(conn, item_id, "update", summary)

            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            checklists = self._fetch_checklists(conn, [item_id])
            return self._serialize_item(row, checklists.get(item_id, []))

    def update_position(self, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")
        pos_x = _validate_float(payload.get("pos_x"), "pos_x", 40, 0, 6000)
        pos_y = _validate_float(payload.get("pos_y"), "pos_y", 36, 0, 6000)
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT id, z_index FROM items WHERE id = ?", (item_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Item '{item_id}' not found.")
            if payload.get("bring_to_front", True):
                max_z = conn.execute("SELECT COALESCE(MAX(z_index), 0) FROM items").fetchone()[0]
                z_index = int(max_z) + 1
            else:
                z_index = _validate_int(payload.get("z_index"), "z_index", int(existing["z_index"]), 1, 1_000_000)
            conn.execute(
                "UPDATE items SET pos_x = ?, pos_y = ?, z_index = ? WHERE id = ?",
                (pos_x, pos_y, z_index, item_id),
            )
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            checklists = self._fetch_checklists(conn, [item_id])
            return self._serialize_item(row, checklists.get(item_id, []))

    def auto_arrange(self, columns: int = 3) -> list[dict[str, Any]]:
        cols = max(1, min(6, int(columns)))
        gap_x = 380
        gap_y = 300
        start_x = 40
        start_y = 36
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT id FROM items WHERE archived = 0 ORDER BY pinned DESC, updated_at DESC"
            ).fetchall()
            for idx, r in enumerate(rows):
                col = idx % cols
                row_idx = idx // cols
                conn.execute(
                    "UPDATE items SET pos_x = ?, pos_y = ?, z_index = ? WHERE id = ?",
                    (start_x + col * gap_x, start_y + row_idx * gap_y, idx + 1, r["id"]),
                )
            _log_activity(conn, None, "arrange", f"Auto-arranged {len(rows)} cards on the plane Canvas")
        return self.list_items(archived=False, sort="canvas")

    def delete_item(self, item_id: str) -> dict[str, Any]:
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT title FROM items WHERE id = ?", (item_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Item '{item_id}' not found.")
            conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
            _log_activity(conn, None, "delete", f"Deleted: {existing['title']}")
            return {"deleted": True, "id": item_id}

    def duplicate_item(self, item_id: str) -> dict[str, Any]:
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Item '{item_id}' not found.")
            new_id = str(uuid.uuid4())
            now = utc_now_iso()
            max_z = conn.execute("SELECT COALESCE(MAX(z_index), 0) FROM items").fetchone()[0]
            new_title = f"{existing['title']} (Copy)"[:160]
            conn.execute(
                """
                INSERT INTO items (
                    id, title, content, item_type, status, priority, color,
                    tags_json, pinned, archived, due_date, pos_x, pos_y, z_index,
                    counter_value, counter_target, counter_unit, language,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id,
                    new_title,
                    existing["content"],
                    existing["item_type"],
                    existing["status"],
                    existing["priority"],
                    existing["color"],
                    existing["tags_json"],
                    0,
                    0,
                    existing["due_date"],
                    min(5600, existing["pos_x"] + 36),
                    min(5600, existing["pos_y"] + 36),
                    int(max_z) + 1,
                    existing["counter_value"],
                    existing["counter_target"],
                    existing["counter_unit"],
                    existing["language"],
                    now,
                    now,
                ),
            )
            checklist_rows = conn.execute(
                "SELECT text, done, position FROM checklist_items WHERE item_id = ? ORDER BY position ASC",
                (item_id,),
            ).fetchall()
            for r in checklist_rows:
                conn.execute(
                    """
                    INSERT INTO checklist_items (id, item_id, text, done, position, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (str(uuid.uuid4()), new_id, r["text"], r["done"], r["position"], now),
                )
            _log_activity(conn, new_id, "duplicate", f"Duplicated: {existing['title']}")
            row = conn.execute("SELECT * FROM items WHERE id = ?", (new_id,)).fetchone()
            checklists = self._fetch_checklists(conn, [new_id])
            return self._serialize_item(row, checklists.get(new_id, []))

    def add_checklist_entry(self, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        text = str(payload.get("text", "")).strip()
        if not text:
            raise ValidationError("Checklist entry text is required.")
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Item '{item_id}' not found.")
            max_pos = conn.execute(
                "SELECT COALESCE(MAX(position), -1) FROM checklist_items WHERE item_id = ?",
                (item_id,),
            ).fetchone()[0]
            cid = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO checklist_items (id, item_id, text, done, position, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (cid, item_id, text[:240], _bool_int(payload.get("done", False)), int(max_pos) + 1, now),
            )
            conn.execute("UPDATE items SET updated_at = ? WHERE id = ?", (now, item_id))
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            checklists = self._fetch_checklists(conn, [item_id])
            return self._serialize_item(row, checklists.get(item_id, []))

    def update_checklist_entry(self, item_id: str, entry_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            entry = conn.execute(
                "SELECT * FROM checklist_items WHERE id = ? AND item_id = ?",
                (entry_id, item_id),
            ).fetchone()
            if not entry:
                raise NotFoundError(f"Checklist entry '{entry_id}' not found.")
            new_text = str(payload.get("text", entry["text"])).strip()
            if not new_text:
                raise ValidationError("Checklist entry text cannot be empty.")
            new_done = _bool_int(payload["done"]) if "done" in payload else entry["done"]
            conn.execute(
                "UPDATE checklist_items SET text = ?, done = ? WHERE id = ? AND item_id = ?",
                (new_text[:240], new_done, entry_id, item_id),
            )
            conn.execute("UPDATE items SET updated_at = ? WHERE id = ?", (now, item_id))
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            checklists = self._fetch_checklists(conn, [item_id])
            return self._serialize_item(row, checklists.get(item_id, []))

    def delete_checklist_entry(self, item_id: str, entry_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                "DELETE FROM checklist_items WHERE id = ? AND item_id = ?",
                (entry_id, item_id),
            )
            if cur.rowcount == 0:
                raise NotFoundError(f"Checklist entry '{entry_id}' not found.")
            conn.execute("UPDATE items SET updated_at = ? WHERE id = ?", (now, item_id))
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            checklists = self._fetch_checklists(conn, [item_id])
            return self._serialize_item(row, checklists.get(item_id, []))

    def adjust_counter(self, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Item '{item_id}' not found.")
            if payload.get("reset"):
                new_val = 0
            elif "value" in payload:
                new_val = _validate_int(payload["value"], "value", 0, 0, 1_000_000)
            else:
                delta = _validate_int(payload.get("delta", 1), "delta", 1, -10_000, 10_000)
                new_val = max(0, min(1_000_000, int(existing["counter_value"]) + delta))
            conn.execute(
                "UPDATE items SET counter_value = ?, updated_at = ? WHERE id = ?",
                (new_val, now, item_id),
            )
            if new_val >= int(existing["counter_target"]) and int(existing["counter_value"]) < int(existing["counter_target"]):
                _log_activity(conn, item_id, "milestone", f"Reached target on '{existing['title']}'!")
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            checklists = self._fetch_checklists(conn, [item_id])
            return self._serialize_item(row, checklists.get(item_id, []))

    def list_tags(self) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT tags_json FROM items WHERE archived = 0").fetchall()
        for r in rows:
            try:
                tags = json.loads(r["tags_json"]) if r["tags_json"] else []
            except json.JSONDecodeError:
                tags = []
            for tag in tags:
                key = str(tag).strip().lower()
                if key:
                    counts[key] = counts.get(key, 0) + 1
        return [
            {"tag": tag, "count": count}
            for tag, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]

    def get_stats(self) -> dict[str, Any]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT status, item_type, pinned, archived FROM items").fetchall()
            checklist_totals = conn.execute(
                """
                SELECT COUNT(*) AS total, COALESCE(SUM(done), 0) AS done
                FROM checklist_items ci
                JOIN items i ON i.id = ci.item_id
                WHERE i.archived = 0
                """
            ).fetchone()
            recent = conn.execute(
                "SELECT id, item_id, action, summary, created_at FROM activity_log ORDER BY id DESC LIMIT 12"
            ).fetchall()

        active = [r for r in rows if not r["archived"]]
        archived_count = len(rows) - len(active)
        by_status = {"todo": 0, "in_progress": 0, "done": 0}
        by_type = {"note": 0, "checklist": 0, "snippet": 0, "tracker": 0}
        pinned_count = 0

        for r in active:
            by_status[r["status"]] = by_status.get(r["status"], 0) + 1
            by_type[r["item_type"]] = by_type.get(r["item_type"], 0) + 1
            if r["pinned"]:
                pinned_count += 1

        total_active = len(active)
        completion_pct = round((by_status["done"] / total_active) * 100) if total_active else 0
        cl_total = int(checklist_totals["total"])
        cl_done = int(checklist_totals["done"])
        daily_today = self.get_daily_summary(dt_date.today().isoformat())

        return {
            "total": total_active,
            "archived": archived_count,
            "pinned": pinned_count,
            "completion_pct": completion_pct,
            "by_status": by_status,
            "by_type": by_type,
            "checklist": {
                "total": cl_total,
                "done": cl_done,
                "pct": round((cl_done / cl_total) * 100) if cl_total else 0,
            },
            "daily_today": daily_today,
            "tags_count": len(self.list_tags()),
            "recent_activity": [dict(r) for r in recent],
        }

    # ========== DAILY TASKS ==========
    def _task_streak(self, done_dates: set[str], ref_date_str: str) -> int:
        ref = dt_date.fromisoformat(ref_date_str)
        streak = 0
        cursor = ref if ref_date_str in done_dates else ref - timedelta(days=1)
        while cursor.isoformat() in done_dates:
            streak += 1
            cursor -= timedelta(days=1)
        return streak

    def _serialize_daily_task(
        self,
        row: sqlite3.Row,
        target_date: str,
        done_dates: set[str],
    ) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "description": row["description"],
            "category": row["category"],
            "priority": row["priority"],
            "time_slot": row["time_slot"],
            "repeat_daily": bool(row["repeat_daily"]),
            "task_date": row["task_date"],
            "color": row["color"],
            "position": row["position"],
            "archived": bool(row["archived"]),
            "done": target_date in done_dates,
            "streak": self._task_streak(done_dates, target_date) if row["repeat_daily"] else 0,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def get_daily_summary(self, date_str: str | None = None) -> dict[str, Any]:
        target_date = _clean_date_str(date_str)
        data = self.list_daily_tasks(date_str=target_date)
        return data["summary"]

    def list_daily_tasks(
        self,
        *,
        date_str: str | None = None,
        category: str | None = None,
        status: str | None = None,
        include_archived: bool = False,
    ) -> dict[str, Any]:
        target_date = _clean_date_str(date_str)
        ref_date = dt_date.fromisoformat(target_date)
        if category:
            category = _validate_choice(category, VALID_TASK_CATEGORIES, "category")

        with get_connection(self.db_path) as conn:
            arch_clause = "" if include_archived else "WHERE archived = 0"
            all_rows = conn.execute(
                f"""
                SELECT * FROM daily_tasks
                {arch_clause}
                ORDER BY
                    CASE WHEN time_slot IS NULL OR time_slot = '' THEN 1 ELSE 0 END,
                    time_slot ASC,
                    position ASC,
                    created_at ASC
                """
            ).fetchall()

            task_ids = [r["id"] for r in all_rows]
            done_map: dict[str, set[str]] = {tid: set() for tid in task_ids}
            if task_ids:
                placeholders = ",".join("?" for _ in task_ids)
                log_rows = conn.execute(
                    f"""
                    SELECT task_id, log_date FROM daily_task_logs
                    WHERE done = 1 AND task_id IN ({placeholders})
                    """,
                    task_ids,
                ).fetchall()
                for lr in log_rows:
                    done_map[lr["task_id"]].add(lr["log_date"])

        # Tasks visible on target_date: recurring daily OR scheduled specifically for target_date
        applicable_rows = [
            r for r in all_rows if r["repeat_daily"] or r["task_date"] == target_date
        ]
        all_for_day = [
            self._serialize_daily_task(r, target_date, done_map.get(r["id"], set()))
            for r in applicable_rows
        ]

        total = len(all_for_day)
        done_count = sum(1 for t in all_for_day if t["done"])
        pct = round((done_count / total) * 100) if total else 0

        # Build 7-day momentum strip ending at target_date
        week: list[dict[str, Any]] = []
        for offset in range(6, -1, -1):
            d = ref_date - timedelta(days=offset)
            d_str = d.isoformat()
            day_applicable = [
                r for r in all_rows if r["repeat_daily"] or r["task_date"] == d_str
            ]
            d_total = len(day_applicable)
            d_done = sum(1 for r in day_applicable if d_str in done_map.get(r["id"], set()))
            d_pct = round((d_done / d_total) * 100) if d_total else 0
            week.append(
                {
                    "date": d_str,
                    "label": d.strftime("%a"),
                    "day_num": d.day,
                    "total": d_total,
                    "done": d_done,
                    "pct": d_pct,
                }
            )

        # Overall daily streak: consecutive days with >= 1 task completed
        any_done_dates: set[str] = set()
        for dates in done_map.values():
            any_done_dates.update(dates)
        overall_streak = self._task_streak(any_done_dates, target_date)

        # Apply optional UI filters after computing true day summary
        tasks = all_for_day
        if category:
            tasks = [t for t in tasks if t["category"] == category]
        if status == "done":
            tasks = [t for t in tasks if t["done"]]
        elif status == "todo":
            tasks = [t for t in tasks if not t["done"]]

        return {
            "date": target_date,
            "tasks": tasks,
            "summary": {
                "total": total,
                "done": done_count,
                "remaining": max(0, total - done_count),
                "pct": pct,
                "streak_days": overall_streak,
            },
            "week": week,
        }

    def get_daily_task(self, task_id: str, date_str: str | None = None) -> dict[str, Any]:
        target_date = _clean_date_str(date_str)
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM daily_tasks WHERE id = ?", (task_id,)).fetchone()
            if not row:
                raise NotFoundError(f"Daily task '{task_id}' not found.")
            log_rows = conn.execute(
                "SELECT log_date FROM daily_task_logs WHERE task_id = ? AND done = 1",
                (task_id,),
            ).fetchall()
            done_dates = {lr["log_date"] for lr in log_rows}
            return self._serialize_daily_task(row, target_date, done_dates)

    def create_daily_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")
        title = str(payload.get("title", "")).strip()
        if not title:
            raise ValidationError("title is required.")
        if len(title) > 160:
            raise ValidationError("title must be 160 characters or fewer.")

        description = str(payload.get("description", "")).strip()[:500]
        category = _validate_choice(payload.get("category", "general"), VALID_TASK_CATEGORIES, "category")
        priority = _validate_choice(payload.get("priority", "medium"), VALID_PRIORITIES, "priority")
        color = _validate_choice(payload.get("color", "sky"), VALID_COLORS, "color")
        time_slot = _clean_time_slot(payload.get("time_slot"))
        repeat_daily = _bool_int(payload.get("repeat_daily", True))
        target_date = _clean_date_str(payload.get("date") or payload.get("task_date"))
        task_date = None if repeat_daily else target_date

        now = utc_now_iso()
        tid = str(uuid.uuid4())
        with get_connection(self.db_path) as conn:
            max_pos = conn.execute("SELECT COALESCE(MAX(position), -1) FROM daily_tasks").fetchone()[0]
            conn.execute(
                """
                INSERT INTO daily_tasks (
                    id, title, description, category, priority, time_slot,
                    repeat_daily, task_date, color, position, archived, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    tid,
                    title,
                    description,
                    category,
                    priority,
                    time_slot,
                    repeat_daily,
                    task_date,
                    color,
                    int(max_pos) + 1,
                    now,
                    now,
                ),
            )
            if _bool_int(payload.get("done", False)):
                conn.execute(
                    """
                    INSERT OR REPLACE INTO daily_task_logs (task_id, log_date, done, completed_at)
                    VALUES (?, ?, 1, ?)
                    """,
                    (tid, target_date, now),
                )
            _log_activity(conn, tid, "daily_create", f"Added daily task: {title}")
        return self.get_daily_task(tid, date_str=target_date)

    def update_daily_task(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")
        updates: dict[str, Any] = {}
        if "title" in payload:
            title = str(payload["title"]).strip()
            if not title:
                raise ValidationError("title cannot be empty.")
            if len(title) > 160:
                raise ValidationError("title must be 160 characters or fewer.")
            updates["title"] = title
        if "description" in payload:
            updates["description"] = str(payload["description"]).strip()[:500]
        if "category" in payload:
            updates["category"] = _validate_choice(payload["category"], VALID_TASK_CATEGORIES, "category")
        if "priority" in payload:
            updates["priority"] = _validate_choice(payload["priority"], VALID_PRIORITIES, "priority")
        if "color" in payload:
            updates["color"] = _validate_choice(payload["color"], VALID_COLORS, "color")
        if "time_slot" in payload:
            updates["time_slot"] = _clean_time_slot(payload["time_slot"])
        if "repeat_daily" in payload:
            updates["repeat_daily"] = _bool_int(payload["repeat_daily"])
            if updates["repeat_daily"]:
                updates["task_date"] = None
            elif "task_date" not in payload:
                updates["task_date"] = _clean_date_str(payload.get("date"))
        if "task_date" in payload:
            raw_td = payload["task_date"]
            updates["task_date"] = None if raw_td in (None, "") else _clean_date_str(raw_td, default_today=False)
        if "position" in payload:
            updates["position"] = _validate_int(payload["position"], "position", 0, 0, 100_000)
        if "archived" in payload:
            updates["archived"] = _bool_int(payload["archived"])

        ref_date = _clean_date_str(payload.get("date"))
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT id FROM daily_tasks WHERE id = ?", (task_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Daily task '{task_id}' not found.")
            updates["updated_at"] = now
            set_sql = ", ".join(f"{col} = ?" for col in updates.keys())
            conn.execute(f"UPDATE daily_tasks SET {set_sql} WHERE id = ?", (*updates.values(), task_id))
        return self.get_daily_task(task_id, date_str=ref_date)

    def toggle_daily_task(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        target_date = _clean_date_str(payload.get("date"))
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT id, title FROM daily_tasks WHERE id = ?", (task_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Daily task '{task_id}' not found.")
            log = conn.execute(
                "SELECT done FROM daily_task_logs WHERE task_id = ? AND log_date = ?",
                (task_id, target_date),
            ).fetchone()
            currently_done = bool(log and log["done"])
            new_done = bool(payload["done"]) if "done" in payload else not currently_done

            if new_done:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO daily_task_logs (task_id, log_date, done, completed_at)
                    VALUES (?, ?, 1, ?)
                    """,
                    (task_id, target_date, now),
                )
                _log_activity(conn, task_id, "daily_done", f"Completed daily task: {existing['title']}")
            else:
                conn.execute(
                    "DELETE FROM daily_task_logs WHERE task_id = ? AND log_date = ?",
                    (task_id, target_date),
                )
        return self.get_daily_task(task_id, date_str=target_date)

    def delete_daily_task(self, task_id: str) -> dict[str, Any]:
        with get_connection(self.db_path) as conn:
            existing = conn.execute("SELECT title FROM daily_tasks WHERE id = ?", (task_id,)).fetchone()
            if not existing:
                raise NotFoundError(f"Daily task '{task_id}' not found.")
            conn.execute("DELETE FROM daily_tasks WHERE id = ?", (task_id,))
            _log_activity(conn, None, "daily_delete", f"Deleted daily task: {existing['title']}")
            return {"deleted": True, "id": task_id}

    def reset_daily_date(self, date_str: str | None = None) -> dict[str, Any]:
        target_date = _clean_date_str(date_str)
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM daily_task_logs WHERE log_date = ?", (target_date,))
            _log_activity(conn, None, "daily_reset", f"Reset {cur.rowcount} daily completion(s) for {target_date}")
        return self.list_daily_tasks(date_str=target_date)

    def get_settings(self) -> dict[str, Any]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        raw = {r["key"]: r["value"] for r in rows}
        return {
            "plane_name": raw.get("plane_name", "My-plane"),
            "theme": raw.get("theme", "dark"),
            "snap_to_grid": raw.get("snap_to_grid", "true") == "true",
            "show_stats": raw.get("show_stats", "true") == "true",
        }

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("Request body must be a JSON object.")
        now = utc_now_iso()
        updates: dict[str, str] = {}
        if "plane_name" in payload:
            name = str(payload["plane_name"]).strip()[:48]
            if not name:
                raise ValidationError("plane_name cannot be empty.")
            updates["plane_name"] = name
        if "theme" in payload:
            updates["theme"] = _validate_choice(payload["theme"], VALID_THEMES, "theme")
        if "snap_to_grid" in payload:
            updates["snap_to_grid"] = "true" if _bool_int(payload["snap_to_grid"]) else "false"
        if "show_stats" in payload:
            updates["show_stats"] = "true" if _bool_int(payload["show_stats"]) else "false"

        if updates:
            with get_connection(self.db_path) as conn:
                for key, value in updates.items():
                    conn.execute(
                        """
                        INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
                        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                        """,
                        (key, value, now),
                    )
        return self.get_settings()

    def export_workspace(self) -> dict[str, Any]:
        return {
            "app": "My-plane",
            "exported_at": utc_now_iso(),
            "settings": self.get_settings(),
            "items": self.list_items(archived=None, sort="created"),
            "daily_tasks": self.list_daily_tasks(include_archived=True)["tasks"],
        }

    def import_workspace(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise ValidationError("Import payload must contain an 'items' array.")
        replace = bool(payload.get("replace", False))
        raw_items = payload["items"][:500]
        if replace:
            with get_connection(self.db_path) as conn:
                conn.execute("DELETE FROM items")
        imported = 0
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("title", "")).strip()
            if not title:
                continue
            self.create_item(raw)
            imported += 1
        imported_daily = 0
        if isinstance(payload.get("daily_tasks"), list):
            if replace:
                with get_connection(self.db_path) as conn:
                    conn.execute("DELETE FROM daily_tasks")
            for raw in payload["daily_tasks"][:200]:
                if isinstance(raw, dict) and str(raw.get("title", "")).strip():
                    self.create_daily_task(raw)
                    imported_daily += 1
        if isinstance(payload.get("settings"), dict):
            self.update_settings(payload["settings"])
        with get_connection(self.db_path) as conn:
            _log_activity(conn, None, "import", f"Imported {imported} item(s) and {imported_daily} daily task(s)")
        return {"imported": imported, "imported_daily": imported_daily, "replace": replace}
