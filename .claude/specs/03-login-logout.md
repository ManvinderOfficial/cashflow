# Spec: Login and Logout

## Overview
Step 3 lets a registered user sign in and sign out. The existing `/login` page gets a working POST handler that looks up the user by email, checks the submitted password against the werkzeug hash stored in `users.password_hash`, and on success stores the user's id in a Flask session cookie. `/logout` clears that session and sends the visitor back to the landing page. This is the first feature that tracks who is logged in, so it adds the `app.secret_key` that Flask sessions need. It is the prerequisite for the profile page (Step 4) and every expense route (Steps 7–9), which must be scoped to the logged-in user.

## Depends on
- Step 1 — Database setup (`get_db()`, `users` table).
- Step 2 — Registration (`get_user_by_email()`, `create_user()`, the `/login` success banner, and the `auth-error` / `auth-success` styles).

## Routes
- `GET /login` — render the sign-in form. If the user is already logged in, redirect to `/profile` — public
- `POST /login` — validate the form, check the credentials, store `user_id` in the session, redirect to `/profile` on success; re-render the form with a generic error on failure — public
- `GET /logout` — clear the session and redirect to `/` — public (harmless when already logged out)

`/profile` is still a placeholder until Step 4, so a successful login lands on the placeholder text. That is expected.

## Database changes
No database changes. The existing `users` table already holds `email` (UNIQUE) and `password_hash`. Reuse `get_user_by_email()` from `database/db.py`; do not add new columns or tables.

## Templates
- **Create:** none
- **Modify:**
  - `templates/login.html`
    - Re-populate the email field after a failed attempt with `value="{{ email or '' }}"`. Never re-populate the password field.
    - Keep the existing `{% if registered %}` success banner and `{% if error %}` block unchanged.
    - The form already posts to `/login` with `method="POST"`; no change to the form action is needed.
  - `templates/base.html`
    - In the navbar, show a **Log out** link (`url_for('logout')`) when `session.user_id` is set, and keep the existing **Get started** link for logged-out visitors. Use the existing `nav-cta` class for the link.
    - Also show a **Sign in** link (`url_for('login')`) to logged-out visitors, using the existing `nav-links a` styling.

## Files to change
- `app.py`
  - Set `app.secret_key` from the environment: `app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")`. Add `import os`.
  - `/login` route: add `methods=["GET", "POST"]`. On GET, redirect logged-in users to `/profile`; otherwise render `login.html` with `registered`. On POST, read `email` and `password`, normalise the email to lowercase and strip whitespace, validate, look up the user, verify the password, set `session["user_id"]`, and redirect to `/profile`.
  - `/logout` route: replace the placeholder body with `session.clear()` and `redirect(url_for("landing"))`. Keep the route path and function name.
  - Imports: add `session` from Flask and `check_password_hash` from `werkzeug.security`; keep the existing imports.
  - Keep `/profile`, `/expenses/add`, `/expenses/<id>/edit`, `/expenses/<id>/delete` placeholders unchanged.
- `templates/login.html` — sticky email value; error banner unchanged.
- `templates/base.html` — logged-in / logged-out navbar links.
- `database/db.py` — no changes expected. Only add a helper if the view becomes hard to read; otherwise keep the lookup in the view via `get_user_by_email()`.

## Files to create
- None

## New dependencies
No new dependencies. Use `werkzeug.security.check_password_hash` (already installed with Flask/werkzeug) and Flask's built-in `session`.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only — never build SQL with f-strings or `%` formatting
- Passwords hashed with werkzeug; verify with `check_password_hash`. Never store, compare, or log plain-text passwords, and never log the submitted password
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Validation rules for `POST /login` (server-side, in the view, checked in this order):
  1. `email` and `password` are both required; strip whitespace from `email` and lowercase it
  2. If either is empty, re-render the form with `error="All fields are required."`
- Authentication rules:
  3. Look up the user with `get_user_by_email(email)`. If no user exists **or** `check_password_hash` fails, re-render the form with the **same** generic error: `"Invalid email or password."` Do not reveal which field was wrong.
  4. On success, store only `session["user_id"] = user["id"]`. Do not store the email, name, or password in the session.
  5. Call `session.clear()` before setting `user_id` to avoid session fixation.
- Error messages are shown through the existing `error` variable in `login.html`; do not add a new error mechanism
- On a failed login, the password field is empty; the email field keeps its value
- `/logout` must work whether or not a user is logged in
- Session cookie settings: keep Flask defaults; do not disable `HttpOnly`
- `SECRET_KEY` must come from the environment when set; the fallback is for local development only
- Keep existing placeholder routes (`/profile`, `/expenses/...`) unchanged apart from what is described above

## Definition of done
- [ ] `GET /login` still renders the form, and shows the success banner only when `?registered=1` is present
- [ ] Logging in with the seeded demo account (`demo@spendly.com` / `demo123`) redirects to `/profile` (placeholder text is shown)
- [ ] Logging in with an email in a different case (e.g. `DEMO@spendly.com`) succeeds
- [ ] A wrong password shows "Invalid email or password." and does not log the user in
- [ ] An unknown email shows the same "Invalid email or password." message as a wrong password
- [ ] Submitting with an empty email or password shows "All fields are required."
- [ ] After a failed login the email field keeps its value and the password field is empty
- [ ] After a successful login the navbar shows **Log out** and no longer shows **Get started**
- [ ] Visiting `GET /logout` clears the session, redirects to `/`, and the navbar shows **Get started** again
- [ ] Visiting `GET /logout` while logged out does not error and redirects to `/`
- [ ] A logged-in user visiting `GET /login` is redirected to `/profile`
- [ ] The session cookie contains only the user id, not the email or password
- [ ] The stored `password_hash` is never equal to the plain-text password and is not changed by logging in
- [ ] Logging in with an SQL-injection string such as `' OR '1'='1` as the email does not log the user in
- [ ] The app starts without errors and `/`, `/register`, `/login`, `/terms`, `/privacy` still load
- [ ] The placeholder routes `/profile`, `/expenses/add` still return their placeholder text
