# My-plane ✈

A modern, dynamic spatial note board & task cockpit powered by a live **Python + SQLite REST API** with zero external build steps or package installs required.

## Highlights

- **plane Canvas (Spatial Freeform Board)** — Drag notes, checklists, code snippets, and action trackers anywhere on a dot-grid canvas. Double-click empty space to drop a new card right there. Toggle snap-to-grid, zoom in/out, or click **Auto-Arrange**.
- **Dynamic Cards** — Not just static notes:
  - **Notes**: Markdown formatting (`**bold**`, `*italic*`, lists, blockquotes, `` `code` ``, links) with Write/Preview editor.
  - **Checklists**: Toggle tasks and add new items inline right on the card with a live progress bar.
  - **Code Snippets**: Monospace block with one-click copy.
  - **Action Trackers**: Interactive **−1 / +1 / ↺** habit & goal counter widgets.
- **Flight Board (Kanban)** — Drag and drop cards between **planened**, **In Flight**, and **Landed**.
- **Daily Tasks** — Recurring daily habits & one-off scheduled tasks with time slots, category filters, **progress ring**, **daily streaks**, **date switcher**, and a **7-day completion momentum strip**.
- **Command Palette (`Ctrl+K`) & Instant Search (`/`)** — Jump to cards, switch views, or run actions keyboard-first.
- **Dark & Light Themes** — Obsidian Aurora dark mode and Daylight Sky light mode, persisted in SQLite.
- **Interactive Backend API Explorer** — Inspect all endpoints, edit JSON payloads, send live requests, check response latency, and copy ready-to-run `cURL` commands.
- **Export / Import Backup** — Download full workspace JSON backups or export individual notes as Markdown (`.md`).

## Quick Start

Requires **Python 3.10+** (standard library only — no `pip install` or `npm install` needed).

```powershell
# Easiest on Windows: double-click start.bat, or run:
.\start.bat

# PowerShell helper (auto-detects a working Python 3.10+ install)
.\start.ps1 -OpenBrowser

# Or directly with Python
python run.py --open
```

### Run Automated Tests

```powershell
python -m unittest discover -s tests -v
```

## Project Structure

```text
My-plane/
├── backend/
│   ├── config.py        # Paths, ports, and validation constants
│   ├── db.py            # SQLite schema (WAL mode) + starter workspace seed
│   ├── repository.py    # Parameterized CRUD, filtering, stats, export/import
│   ├── api.py           # REST API router + static SPA HTTP server
│   └── server.py        # CLI server module entry point
├── frontend/
│   ├── index.html       # Semantic app shell + native <dialog> modals
│   ├── css/             # Design tokens, dark/light themes, layout & components
│   ├── js/              # Fetch API client, Markdown renderer, cards & views
│   └── assets/          # Custom My-plane SVG favicon
├── tests/
│   └── test_api.py      # Integration test suite covering all API routes
├── run.py               # Single-command launcher
├── start.ps1            # Windows PowerShell launcher
└── data/                # Auto-created SQLite database (my_plane.db)
```

## REST API Reference

Base URL: `http://127.0.0.1:8765`

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health status, version, uptime, and endpoint list |
| `GET` | `/api/items` | List items (`?q=`, `?type=`, `?status=`, `?priority=`, `?color=`, `?tag=`, `?pinned=`, `?archived=`, `?sort=`) |
| `POST` | `/api/items` | Create a new card (`note`, `checklist`, `snippet`, `tracker`) |
| `GET` | `/api/items/:id` | Retrieve a single card with its checklist items |
| `PATCH` | `/api/items/:id` | Partially update a card |
| `DELETE` | `/api/items/:id` | Permanently delete a card |
| `PATCH` | `/api/items/:id/position` | Save plane Canvas coordinates (`pos_x`, `pos_y`, `bring_to_front`) |
| `POST` | `/api/items/auto-arrange` | Arrange active cards into a clean canvas grid |
| `POST` | `/api/items/:id/duplicate` | Duplicate an existing card (including checklist entries) |
| `POST` | `/api/items/:id/checklist` | Add a checklist item inline |
| `PATCH` | `/api/items/:id/checklist/:entryId` | Toggle or edit a checklist item |
| `DELETE` | `/api/items/:id/checklist/:entryId` | Remove a checklist item |
| `POST` | `/api/items/:id/counter` | Increment, decrement, set, or reset a tracker counter |
| `GET` | `/api/daily-tasks` | List recurring/scheduled daily tasks (`?date=YYYY-MM-DD`, `?category=`, `?status=`) + streaks & 7-day history |
| `POST` | `/api/daily-tasks` | Create a daily or one-off date task |
| `GET` | `/api/daily-tasks/:id` | Fetch a single daily task |
| `PATCH` | `/api/daily-tasks/:id` | Update a daily task |
| `POST` | `/api/daily-tasks/:id/toggle` | Toggle completion for `{ date }` |
| `DELETE` | `/api/daily-tasks/:id` | Delete a daily task permanently |
| `POST` | `/api/daily-tasks/reset-day` | Uncheck all tasks for `{ date }` |
| `GET` | `/api/tags` | List all active tags with usage counts |
| `GET` | `/api/stats` | Workspace stats, status breakdown, checklist progress & recent activity |
| `GET` | `/api/settings` | Fetch workspace preferences |
| `PATCH` | `/api/settings` | Update preferences (`plane_name`, `theme`, `snap_to_grid`, `show_stats`) |
| `GET` | `/api/export` | Export full workspace as JSON |
| `POST` | `/api/import` | Import workspace JSON backup (`replace: false` by default) |

## Configuration (Environment Variables)

- `MY_plane_HOST` (default `127.0.0.1`)
- `MY_plane_PORT` (default `8765`)
- `MY_plane_DB_PATH` (default `./data/my_plane.db`)
