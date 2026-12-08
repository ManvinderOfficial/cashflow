# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

- Install dependencies into the project venv: `venv/bin/pip install -r requirements.txt` (the venv lives at `./venv`; use its binaries directly, since activation does not persist between shell calls).
- Run the dev server: `venv/bin/python app.py` — serves on http://127.0.0.1:5001 with `debug=True`.
- Tests: `pytest` and `pytest-flask` are pinned in `requirements.txt`, but there is no `tests/` directory yet. Run the suite with `venv/bin/pytest`; a single test with `venv/bin/pytest path/to/test_file.py::test_name`.
- Lint/format: no linter or formatter is configured.

## Architecture

Spendly is a small Flask app (expense tracker) built up step by step. Most of it is still scaffolding:

- `app.py` is the single Flask app object and holds every route. Implemented pages: `/`, `/register`, `/login`, `/terms`, `/privacy`. Everything else (`/logout`, `/profile`, `/expenses/add`, `/expenses/<id>/edit`, `/expenses/<id>/delete`) is a placeholder returning a plain string that names the build step that will implement it. Replace a placeholder with a real view when its step is built, rather than adding parallel routes.
- `database/db.py` is only a stub. Its header describes the intended API: `get_db()` (SQLite connection with `row_factory` and foreign keys enabled), `init_db()` (`CREATE TABLE IF NOT EXISTS` for all tables), and `seed_db()` (sample dev data). `database/__init__.py` is empty. The DB file `expense_tracker.db` is gitignored.
- Templates: `templates/base.html` defines the shared navbar, footer (with links to `/terms` and `/privacy`), and the `title`, `head`, `content`, and `scripts` blocks. Page templates extend it and add page-specific CSS in the `head` block.
- Styling: `static/css/style.css` is the global stylesheet loaded on every page, and `static/css/landing.css` is loaded only by the landing page. Page-level CSS overrides the global rules, so check `style.css` for inherited layout rules (grids, flex, max-width, padding) before writing new styles for a page.
- `static/js/main.js` is currently just a comment; there is no client-side code yet.
- Git: the default branch is `main`, and `origin` is the GitHub remote. `venv/`, `__pycache__/`, `.env`, and `.DS_Store` are gitignored.
