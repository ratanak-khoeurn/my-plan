"""SQLite database initialization, schema migrations, and starter seed data."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from .config import DATA_DIR, DB_PATH


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open a configured SQLite connection with row factory and FK enforcement."""
    target = Path(db_path) if db_path else DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    item_type TEXT NOT NULL DEFAULT 'note'
        CHECK(item_type IN ('note', 'checklist', 'snippet', 'tracker')),
    status TEXT NOT NULL DEFAULT 'todo'
        CHECK(status IN ('todo', 'in_progress', 'done')),
    priority TEXT NOT NULL DEFAULT 'medium'
        CHECK(priority IN ('low', 'medium', 'high')),
    color TEXT NOT NULL DEFAULT 'sky'
        CHECK(color IN ('sky', 'indigo', 'emerald', 'amber', 'rose', 'slate')),
    tags_json TEXT NOT NULL DEFAULT '[]',
    pinned INTEGER NOT NULL DEFAULT 0,
    archived INTEGER NOT NULL DEFAULT 0,
    due_date TEXT,
    pos_x REAL NOT NULL DEFAULT 40,
    pos_y REAL NOT NULL DEFAULT 40,
    z_index INTEGER NOT NULL DEFAULT 1,
    counter_value INTEGER NOT NULL DEFAULT 0,
    counter_target INTEGER NOT NULL DEFAULT 10,
    counter_unit TEXT NOT NULL DEFAULT 'pts',
    language TEXT NOT NULL DEFAULT 'text',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS checklist_items (
    id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    text TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0,
    position INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT,
    action TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general'
        CHECK(category IN ('general', 'work', 'health', 'learning', 'personal')),
    priority TEXT NOT NULL DEFAULT 'medium'
        CHECK(priority IN ('low', 'medium', 'high')),
    time_slot TEXT,
    repeat_daily INTEGER NOT NULL DEFAULT 1,
    task_date TEXT,
    color TEXT NOT NULL DEFAULT 'sky'
        CHECK(color IN ('sky', 'indigo', 'emerald', 'amber', 'rose', 'slate')),
    position INTEGER NOT NULL DEFAULT 0,
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_task_logs (
    task_id TEXT NOT NULL,
    log_date TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 1,
    completed_at TEXT NOT NULL,
    PRIMARY KEY (task_id, log_date),
    FOREIGN KEY (task_id) REFERENCES daily_tasks (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_items_archived ON items(archived);
CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
CREATE INDEX IF NOT EXISTS idx_items_updated ON items(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_checklist_item ON checklist_items(item_id, position);
CREATE INDEX IF NOT EXISTS idx_daily_tasks_archived ON daily_tasks(archived, position);
CREATE INDEX IF NOT EXISTS idx_daily_logs_date ON daily_task_logs(log_date);
"""

DEFAULT_SETTINGS = {
    "plane_name": "My-plane",
    "theme": "dark",
    "snap_to_grid": "true",
    "show_stats": "true",
}


def init_db(db_path: Path | None = None, seed: bool = True) -> None:
    """Create tables, insert default settings, and seed starter notes once."""
    target = Path(db_path) if db_path else DB_PATH
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with get_connection(target) as conn:
        conn.executescript(SCHEMA_SQL)
        now = utc_now_iso()
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (key, value, now),
            )
        if seed:
            count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
            if count == 0:
                _seed_starter_workspace(conn)
            daily_count = conn.execute("SELECT COUNT(*) FROM daily_tasks").fetchone()[0]
            if daily_count == 0:
                _seed_starter_daily_tasks(conn)


def _seed_starter_workspace(conn: sqlite3.Connection) -> None:
    """Populate a welcoming, interactive starter workspace for first-time users."""
    now = datetime.now(timezone.utc).replace(microsecond=0)

    def ts(minutes_ago: int) -> str:
        return (now - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")

    tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")
    next_week = (now + timedelta(days=5)).strftime("%Y-%m-%d")

    starter_items = [
        {
            "id": str(uuid.uuid4()),
            "title": "Welcome to My-plane ✈",
            "content": (
                "Your dynamic **spatial workspace & note board** backed by a live Python + SQLite REST API.\n\n"
                "- **Drag any card** on the plane Canvas — positions save instantly.\n"
                "- **Double-click** empty canvas space to drop a new note right there.\n"
                "- Press `Ctrl+K` for the Command Palette or `/` to search.\n"
                "- Open **API Explorer** to inspect and test every backend endpoint live."
            ),
            "item_type": "note",
            "status": "in_progress",
            "priority": "high",
            "color": "sky",
            "tags": ["welcome", "workspace"],
            "pinned": 1,
            "pos_x": 40,
            "pos_y": 36,
            "z_index": 3,
            "due_date": None,
            "created_at": ts(180),
            "updated_at": ts(12),
            "checklist": [],
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Launch Checklist",
            "content": "Tick items directly on the card — every toggle persists to SQLite via `PATCH /api/items/:id/checklist/:cid`.",
            "item_type": "checklist",
            "status": "in_progress",
            "priority": "high",
            "color": "indigo",
            "tags": ["planening", "launch"],
            "pinned": 1,
            "pos_x": 420,
            "pos_y": 36,
            "z_index": 2,
            "due_date": tomorrow,
            "created_at": ts(160),
            "updated_at": ts(8),
            "checklist": [
                ("Explore the draggable plane Canvas", 1),
                ("Try switching Dark / Light mode", 1),
                ("Create a custom note or snippet", 0),
                ("Move a card on the Flight Board (Kanban)", 0),
                ("Send a test request inside API Explorer", 0),
            ],
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Quick API Example",
            "content": "curl -X POST http://127.0.0.1:8765/api/items \\\n  -H \"Content-Type: application/json\" \\\n  -d '{\n    \"title\": \"New Flight Idea\",\n    \"item_type\": \"note\",\n    \"color\": \"emerald\",\n    \"tags\": [\"api\", \"idea\"]\n  }'",
            "item_type": "snippet",
            "status": "todo",
            "priority": "medium",
            "color": "emerald",
            "tags": ["api", "dev"],
            "pinned": 0,
            "pos_x": 800,
            "pos_y": 36,
            "z_index": 1,
            "language": "bash",
            "due_date": None,
            "created_at": ts(120),
            "updated_at": ts(25),
            "checklist": [],
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Daily Deep Focus",
            "content": "Dynamic tracker widget! Click **+1** or **-1** straight on the card to update progress in real time.",
            "item_type": "tracker",
            "status": "in_progress",
            "priority": "medium",
            "color": "amber",
            "tags": ["habits", "focus"],
            "pinned": 0,
            "pos_x": 40,
            "pos_y": 356,
            "z_index": 1,
            "counter_value": 4,
            "counter_target": 8,
            "counter_unit": "blocks",
            "due_date": tomorrow,
            "created_at": ts(90),
            "updated_at": ts(5),
            "checklist": [],
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Weekend Architecture Notes",
            "content": (
                "> Good tools get out of the way and invite action.\n\n"
                "Next iterations to consider:\n"
                "1. Add recurring reminder webhooks.\n"
                "2. Export boards to Markdown bundle.\n"
                "3. Keyboard-first quick capture flow."
            ),
            "item_type": "note",
            "status": "todo",
            "priority": "low",
            "color": "rose",
            "tags": ["ideas", "roadmap"],
            "pinned": 0,
            "pos_x": 420,
            "pos_y": 356,
            "z_index": 1,
            "due_date": next_week,
            "created_at": ts(60),
            "updated_at": ts(40),
            "checklist": [],
        },
        {
            "id": str(uuid.uuid4()),
            "title": "Backend API Health Verified",
            "content": "SQLite WAL mode enabled, REST CRUD endpoints live, JSON import/export ready, and static SPA served cleanly from a single command.",
            "item_type": "note",
            "status": "done",
            "priority": "low",
            "color": "slate",
            "tags": ["backend", "done"],
            "pinned": 0,
            "pos_x": 800,
            "pos_y": 310,
            "z_index": 1,
            "due_date": None,
            "created_at": ts(240),
            "updated_at": ts(30),
            "checklist": [],
        },
    ]

    for item in starter_items:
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
                item["id"],
                item["title"],
                item["content"],
                item["item_type"],
                item["status"],
                item["priority"],
                item["color"],
                json.dumps(item["tags"]),
                item["pinned"],
                0,
                item["due_date"],
                item["pos_x"],
                item["pos_y"],
                item["z_index"],
                item.get("counter_value", 0),
                item.get("counter_target", 10),
                item.get("counter_unit", "pts"),
                item.get("language", "text"),
                item["created_at"],
                item["updated_at"],
            ),
        )
        for pos, (text, done) in enumerate(item["checklist"]):
            conn.execute(
                """
                INSERT INTO checklist_items (id, item_id, text, done, position, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), item["id"], text, done, pos, item["created_at"]),
            )

    conn.execute(
        "INSERT INTO activity_log (item_id, action, summary, created_at) VALUES (?, ?, ?, ?)",
        (None, "seed", "Initialized My-plane starter workspace", ts(180)),
    )


def _seed_starter_daily_tasks(conn: sqlite3.Connection) -> None:
    """Populate starter daily tasks so the Daily Tasks view feels alive immediately."""
    now_iso = utc_now_iso()
    today_str = datetime.now().strftime("%Y-%m-%d")
    starter_tasks = [
        {
            "title": "Morning flight plane — pick top 3 priorities",
            "description": "Review your plane Canvas and lock in today's must-finish wins.",
            "category": "work",
            "priority": "high",
            "time_slot": "08:30",
            "color": "sky",
            "done_today": True,
        },
        {
            "title": "Deep focus work sprint (90 min)",
            "description": "Silence notifications and move one major card to Landed.",
            "category": "work",
            "priority": "high",
            "time_slot": "09:30",
            "color": "indigo",
            "done_today": False,
        },
        {
            "title": "Hydrate & stretch break",
            "description": "Drink water, step away from the screen for 10 minutes, reset posture.",
            "category": "health",
            "priority": "medium",
            "time_slot": "14:00",
            "color": "emerald",
            "done_today": False,
        },
        {
            "title": "Read or learn something new (30 min)",
            "description": "Capture key takeaways as a quick Note card on My-plane.",
            "category": "learning",
            "priority": "medium",
            "time_slot": "19:00",
            "color": "amber",
            "done_today": False,
        },
        {
            "title": "Evening review & clear tomorrow's board",
            "description": "Check off completed tasks and queue tomorrow's takeoff plane.",
            "category": "personal",
            "priority": "low",
            "time_slot": "21:00",
            "color": "rose",
            "done_today": False,
        },
    ]

    for pos, task in enumerate(starter_tasks):
        tid = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO daily_tasks (
                id, title, description, category, priority, time_slot,
                repeat_daily, task_date, color, position, archived, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, NULL, ?, ?, 0, ?, ?)
            """,
            (
                tid,
                task["title"],
                task["description"],
                task["category"],
                task["priority"],
                task["time_slot"],
                task["color"],
                pos,
                now_iso,
                now_iso,
            ),
        )
        if task["done_today"]:
            conn.execute(
                """
                INSERT INTO daily_task_logs (task_id, log_date, done, completed_at)
                VALUES (?, ?, 1, ?)
                """,
                (tid, today_str, now_iso),
            )

