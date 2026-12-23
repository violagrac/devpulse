# DevPulse — Lightweight Issue & Task Triage App

A full-stack, zero-dependency task and issue triage application built with **Python 3** (stdlib `http.server` + `sqlite3`) and **vanilla JavaScript / HTML5 / CSS3**, backed by an automated integration test suite.

## Why This Project
Built to demonstrate clean full-stack engineering fundamentals without heavy framework boilerplate:
- **RESTful API design** with strict input validation and proper HTTP status codes (`200`, `201`, `400`, `404`).
- **SQLite persistence** using parameterized queries (safe against SQL injection).
- **Accessible, responsive UI** with live debounced search, status/priority filters, and real-time summary stats.
- **Automated integration tests** running against a live ephemeral local server and in-memory SQLite database.

## Quick Start

Requires Python 3.10+ (no `pip install` needed):

```bash
python3 backend/app.py
```

Open `http://127.0.0.1:8080` in your browser.

## Run Automated Tests

```bash
python3 -m unittest discover -s tests -v
```

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Health check (`{"status": "ok"}`) |
| `GET` | `/api/stats` | Task counts by status (`open`, `in_progress`, `done`, `total`) |
| `GET` | `/api/tasks?status=&priority=&q=` | List tasks with optional status, priority, and text search filters |
| `GET` | `/api/tasks/:id` | Fetch a single task by ID |
| `POST` | `/api/tasks` | Create a new task (`title` required, max 140 chars) |
| `PATCH` | `/api/tasks/:id` | Update a task's `title`, `description`, `status`, or `priority` |
| `DELETE` | `/api/tasks/:id` | Delete a task by ID |

## Project Structure

```text
proof-portfolio/
├── backend/
│   └── app.py          # HTTP REST API, validation, and SQLite TaskStore
├── frontend/
│   ├── index.html      # Semantic, accessible UI markup
│   ├── styles.css      # Responsive dark-theme layout
│   └── app.js          # Fetch API client, XSS-safe rendering, live filters
├── tests/
│   └── test_api.py     # Automated CRUD, filtering, stats, and error tests
└── README.md
```
