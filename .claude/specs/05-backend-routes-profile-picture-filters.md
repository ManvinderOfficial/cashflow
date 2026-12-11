# Spec: Backend Routes: Profile Picture and Filters

## Overview
Step 5 adds the backend behind two things the dashboard needs. First, a logged-in user can upload, replace and remove a profile picture, which replaces the initials avatar on `/profile`. Second, the dashboard's expense numbers and list can be narrowed to a custom date range and to a single category, through query parameters on the existing `/profile` route and a JSON endpoint that returns the same filtered list. Both features only read or write data scoped to the signed-in user. Step 4 already has a month/all-time toggle; this step extends it so that the range and category filters can be combined. Amounts stay in ₹ (INR).

## Depends on
- Step 1 — Database setup (`get_db()`, `init_db()`, `users` and `expenses` tables).
- Step 2 — Registration (`users` rows).
- Step 3 — Login and logout (`session["user_id"]`, login redirect).
- Step 4 — Profile page design (`/profile`, `database/queries.py` read helpers, `range` parameter).

## Routes
- `GET /profile` — existing route, extended. Accepts `range=month|all` (unchanged), plus `from=YYYY-MM-DD`, `to=YYYY-MM-DD` and `category=<name>`. The custom date range applies only when both `from` and `to` are present and valid; otherwise `range` decides the period. An unknown `category` value is ignored. Logged-in.
- `GET /api/expenses` — new. Returns JSON `{"expenses": [...], "count": n, "total": x}` for the signed-in user, using the same `from`, `to`, `category` and `range` parameters as `/profile`. Returns `401` with `{"error": "Not logged in."}` if there is no session user. Logged-in.
- `POST /profile/picture` — new. Accepts a multipart upload under the form field `picture`, validates and stores it, and redirects to `/profile`. Logged-in.
- `POST /profile/picture/delete` — new. Removes the user's picture file and clears the database column, then redirects to `/profile`. Logged-in.
- `GET /profile/picture` — new. Serves the signed-in user's picture file, or `404` if none is set. Logged-in.
- `GET /expenses/add`, `GET /expenses/<id>/edit`, `GET /expenses/<id>/delete` — unchanged placeholders for Steps 7–9.

No other routes are added. Do not create parallel versions of `/profile`.

## Database changes
- Add a nullable column `profile_picture TEXT` to `users`. The value is the stored file name only (for example `7_3f9a1c.png`), never a path or user-supplied name.
- `CREATE TABLE IF NOT EXISTS` does not add columns to an existing table. `init_db()` must check `PRAGMA table_info(users)` and run `ALTER TABLE users ADD COLUMN profile_picture TEXT` only when the column is missing, so the function stays safe to call repeatedly.
- Add an index `CREATE INDEX IF NOT EXISTS idx_expenses_user_date ON expenses (user_id, date)`.
- No other schema change. Category values are still validated in Python against the `CATEGORIES` list in `database/db.py`.

New helpers in `database/db.py` (parameterised queries only):
- `set_profile_picture(user_id, filename)` — updates the column; `filename` may be `None` to clear it. Returns nothing.
- `get_profile_picture(user_id)` — returns the stored file name or `None`.

New helpers in `database/queries.py` (read-only, parameterised, filter by `user_id`):
- `build_expense_filters(args)` — turns request arguments into a validated filter dict (`date_from`, `date_to`, `category`). Invalid dates or categories are dropped, not raised.
- `get_filtered_expenses(user_id, filters, limit=None)` — returns the matching rows, newest first.
- `get_filtered_total(user_id, filters)` — returns the total and count for the same filters.

Existing helpers (`get_summary_stats`, `get_category_breakdown`, `get_recent_expenses`) are extended to accept the same filter dict. Their current signatures remain valid for `range`-only calls.

## Templates
- **Create:** none.
- **Modify:**
  - `templates/profile.html` — the avatar block shows the uploaded picture (`<img>` pointing at `GET /profile/picture`) when one is set, and the initials otherwise. Add a small upload form (`POST /profile/picture`, `enctype="multipart/form-data"`) and a remove button (`POST /profile/picture/delete`) near the avatar. Add a filter form (two date inputs and a category select) above the stat row, using `GET /profile`. The filter form must work without JavaScript.
  - `static/css/profile.css` — styles for the picture `<img>`, the upload and filter forms. Use CSS variables only.

## Files to change
- `app.py` — extend the `/profile` view to read the filter parameters; add the `/api/expenses`, `/profile/picture` (GET, POST) and `/profile/picture/delete` routes; keep the `/expenses/...` placeholders unchanged.
- `database/db.py` — add the `profile_picture` migration to `init_db()`, the index, `set_profile_picture()` and `get_profile_picture()`.
- `database/queries.py` — add `build_expense_filters`, `get_filtered_expenses`, `get_filtered_total`; extend the existing helpers to accept filters.
- `templates/profile.html` — avatar, upload and remove controls, and filter form.
- `static/css/profile.css` — styles for the new controls.
- `.gitignore` — add `static/uploads/` so uploaded files are never committed.
- `.claude/skills/frontend-design/SKILL.md` — already updated in this step: the rule against adding an avatar photo was removed at the user's request.

## Files to create
- `static/uploads/avatars/` — created at runtime by the upload route if it does not exist. It is not committed; the directory is created with `os.makedirs(..., exist_ok=True)`.

## New dependencies
No new dependencies. Use Flask's `request.files` and `werkzeug.utils`/`os` for uploads. Image type checks use the file's leading bytes, not the client-supplied MIME type, so no image library is needed.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only — never build SQL with f-strings, `%` formatting or string concatenation of user input. The date filter and category filter must be bound as `?` parameters.
- Passwords hashed with werkzeug (no password handling in this step; do not expose `password_hash` in any template, JSON response or query result)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Every query filters by the session's `user_id`; never accept a user id from the URL, form or JSON body. A picture is served only for the signed-in user.
- Upload validation (server-side, in this order):
  1. A file must be present under `picture`, otherwise re-render the profile with an error.
  2. File size must be 2 MB or less. Reject larger files before reading them fully into memory (set `app.config["MAX_CONTENT_LENGTH"]` or check `Content-Length`).
  3. The extension must be `.png`, `.jpg`, `.jpeg` or `.webp` (case-insensitive).
  4. The leading bytes must match the type: PNG `\x89PNG\r\n\x1a\n`, JPEG `\xff\xd8\xff`, WebP `RIFF....WEBP`. Reject anything else.
- Stored file names are generated by the server: `<user_id>_<random hex>.<ext>`. The user's original file name is never used on disk or in the database.
- Replacing a picture deletes the previous file. Removing a picture deletes the file and sets the column to `NULL`.
- `from` and `to` must be valid `YYYY-MM-DD` dates and `from` must not be after `to`. If either is invalid, ignore both and fall back to `range`.
- `category` must be one of the fixed `CATEGORIES` values from `database/db.py`, compared exactly. Any other value is ignored.
- `/api/expenses` returns JSON only; amounts are numbers (not formatted strings), and it never returns `password_hash` or the stored file name's directory.
- Error messages on forms use the existing `error` variable pattern in templates. Do not add a new error mechanism.
- The profile page must still render every section if JavaScript is disabled.
- Keep `/expenses/...` placeholders unchanged.

## Definition of done
- [ ] Logged out, `GET /api/expenses` returns `401` and JSON `{"error": "Not logged in."}`
- [ ] Logged in as `demo@spendly.com`, `GET /api/expenses` returns only that user's expenses, newest first
- [ ] `GET /api/expenses?from=2026-01-01&to=2026-01-31` returns only expenses dated in that range
- [ ] `GET /api/expenses?from=2026-02-01&to=2026-01-01` (from after to) ignores the dates and falls back to the `range` default
- [ ] `GET /api/expenses?from=bad-date&to=2026-01-31` ignores the dates and does not return an error page
- [ ] `GET /api/expenses?category=Food` returns only Food expenses; `category=Nonsense` ignores the category and does not error
- [ ] Combining a valid date range and a category returns the intersection
- [ ] `GET /profile?from=...&to=...&category=Food` shows the stat row, breakdown and recent list for the same filters
- [ ] Choosing "All time" and then a custom range on the profile page updates the numbers; clearing the dates restores the `range` behaviour
- [ ] The profile page's filter form submits and works with JavaScript disabled
- [ ] Uploading a valid 500 KB PNG to `POST /profile/picture` stores it under `static/uploads/avatars/` with a name starting `<user_id>_`, and the avatar on `/profile` shows the image
- [ ] Uploading a file larger than 2 MB is rejected with a form error and nothing is written to disk
- [ ] Uploading a `.txt` file, or a `.png` extension on a non-image file (for example a text file renamed to `.png`), is rejected with a form error
- [ ] Uploading a second picture replaces the first and deletes the old file from disk
- [ ] `POST /profile/picture/delete` removes the file, sets `users.profile_picture` to `NULL`, and the avatar returns to the initials
- [ ] `GET /profile/picture` returns `404` when the signed-in user has no picture, and returns the image when they do
- [ ] Logged out, `POST /profile/picture` and `POST /profile/picture/delete` redirect to `/login`
- [ ] User A cannot view or replace user B's picture, and cannot see user B's expenses through any filter
- [ ] Running the app against an existing `expense_tracker.db` from Step 4 adds the `profile_picture` column without losing data, and running `init_db()` twice does not error
- [ ] `static/uploads/` does not appear in `git status` after an upload (it is gitignored)
- [ ] `/`, `/register`, `/login`, `/terms`, `/privacy` still load, and `/expenses/add` still returns its placeholder text
