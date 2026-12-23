"""Configuration constants for the My-plane backend server."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "My-plane"
APP_VERSION = "1.0.0"

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
DATA_DIR = Path(os.environ.get("MY_plane_DATA_DIR", str(ROOT_DIR / "data")))
DB_PATH = Path(os.environ.get("MY_plane_DB_PATH", str(DATA_DIR / "my_plane.db")))

DEFAULT_HOST = os.environ.get("MY_plane_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("MY_plane_PORT", "8765"))

MAX_BODY_BYTES = 2 * 1024 * 1024  # 2 MiB JSON payload safety limit

VALID_TYPES = ("note", "checklist", "snippet", "tracker")
VALID_STATUSES = ("todo", "in_progress", "done")
VALID_PRIORITIES = ("low", "medium", "high")
VALID_COLORS = ("sky", "indigo", "emerald", "amber", "rose", "slate")
VALID_THEMES = ("dark", "light")
VALID_TASK_CATEGORIES = ("general", "work", "health", "learning", "personal")
