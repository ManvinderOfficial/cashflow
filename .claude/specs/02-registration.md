# Spec: Registration

## Overview
Step 2 turns the existing `/register` page into a working sign-up flow. Visitors submit their name, email, password and a password confirmation. The app validates the input, including that both password fields match, and stores a new user in the `users` table with a werkzeug-hashed password. On success the user is redirected to the login page, which shows a clear success message confirming the account was created. Duplicate emails are rejected with a clear error. This is the first feature that writes user data, and it is the prerequisite for login (Step 3), profile (Step 4) and all expense tracking, which are scoped to a logged-in user.

## Depends on
- Step 1 — Database setup (`get_db()`, `init_db()`, `users` table with a UNIQUE email constraint).

## Workflow
1. User opens `GET /register` and sees the form: full name, email, password, confirm password.
2. User submits `POST /register`.
3. Server validates in order (see Validation rules). On the first failure the form is re-rendered with an error; no row is written.
4. On success the server creates the user with a hashed password.
5. Server redirects (`302`) to `GET /login?registered=1`.
6. The login page shows a success message: "Your account has been created. Please sign in." (Shown only when `registered=1` is present in the query string.)
7. No auto-login. The user signs in manually (Step 3).

## Routes
- `GET /register` — render the registration form (already exists; unchanged behaviour) — public
- `POST /register` — validate the form, create the user, redirect to `/login?registered=1` on success; re-render the form with an error on failure — public

## Database changes
No schema changes. The existing `users` table (`id`, `name`, `email` UNIQUE, `password_hash`, `created_at`) is sufficient. Confirm password is never stored.

New helper functions in `database/db.py` (parameterised queries only):
- `get_user_by_email(email)` — returns the matching `sqlite3.Row` or `None`
- `create_user(name, email, password)` — hashes the password with `generate_password_hash` and inserts the row; returns the new user id

Duplicate detection should rely on the UNIQUE constraint raising `sqlite3.IntegrityError`, with the view translating it into a friendly message. `get_user_by_email` is used for an early check so the common case does not depend on exception handling.

## Templates
- **Create:** none
- **Modify:**
  - `templates/register.html`
    - Add a **Confirm password** field: `<input type="password" name="confirm_password" id="confirm_password" ...>` with its own `<label>`, placed directly below the password field, `required`, same `form-group` / `form-input` classes.
    - Re-populate name and email after an error with `value="{{ name or '' }}"` and `value="{{ email or '' }}"`. Never re-populate either password field.
    - Keep the existing `{% if error %}` block.
  - `templates/login.html`
    - Add a success banner shown when the query parameter `registered` is `1`, using the existing `auth-*` styling pattern with the success colours from `style.css` variables (for example `--accent-light` background and `--accent` text). Do not hardcode hex values. If no suitable success class exists in `style.css`, add a small `.auth-success` rule using CSS variables only; this is the only permitted CSS addition.
    - The template reads the flag from `request.args` (or a `registered` value passed by the view). Do not render the banner for any other value.

## Files to change
- `app.py`
  - `/register` route: add `methods=["GET", "POST"]`; handle POST (read `name`, `email`, `password`, `confirm_password`; validate; call `get_user_by_email` / `create_user`; redirect to `url_for('login', registered=1)` or re-render with `error`).
  - `/login` route: pass `registered` into the template context (only the value `"1"` enables the banner). Login logic itself is not implemented in this step.
  - Imports: `redirect`, `request`, `url_for` from Flask; `sqlite3`; `create_user`, `get_user_by_email` from `database.db`.
- `database/db.py` — add `get_user_by_email()` and `create_user()`.
- `templates/register.html` — confirm password field; sticky name/email values.
- `templates/login.html` — success banner when `registered=1`.
- `static/css/style.css` — only if no existing success style is available; use CSS variables only.

## Files to create
- None

## New dependencies
No new dependencies. Use `werkzeug.security.generate_password_hash` (already installed with Flask/werkzeug).

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only — never build SQL with f-strings or `%` formatting
- Passwords hashed with werkzeug (`generate_password_hash`); never store or log plain-text passwords, and never log `confirm_password`
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Validation rules (server-side, in the view, checked in this order):
  1. `name`, `email`, `password`, `confirm_password` are all required; strip whitespace from `name` and `email`
  2. `email` must contain `@` and a domain part with a `.` (simple check is enough)
  3. `password` must be at least 8 characters
  4. `password` and `confirm_password` must match exactly (no trimming); error: "Passwords do not match."
  5. Email is normalised to lowercase before lookup and insert
  6. Email must not already exist (pre-check via `get_user_by_email`, plus `IntegrityError` handling on insert)
- Error messages are shown through the existing `error` variable in `register.html`; do not add a new error mechanism
- On a validation error, neither password field is re-populated
- The success message is passed by the redirect query parameter `registered=1`. Do not use `flash()` or Flask sessions in this step, since that would require `app.secret_key`, which belongs to Step 3
- Do not auto-login after registration in this step (login is Step 3)
- Keep existing placeholder routes (`/logout`, `/profile`, etc.) unchanged

## Definition of done
- [ ] `GET /register` renders the registration form with full name, email, password and confirm password fields
- [ ] Submitting valid details creates a row in `users` with a hashed `password_hash` (not the plain password)
- [ ] After successful registration the browser is redirected to `/login?registered=1`
- [ ] The login page shows a clear success message ("Your account has been created. Please sign in.") after a successful registration
- [ ] Visiting `/login` directly (no `registered` parameter) does not show the success message
- [ ] Submitting an email that already exists shows an error message on the form and does not create a row
- [ ] Email comparison is case-insensitive: `Test@Example.com` is rejected if `test@example.com` already exists
- [ ] Submitting with any required field empty (including confirm password) shows an error and does not create a row
- [ ] A password shorter than 8 characters shows an error and does not create a row
- [ ] Mismatched password and confirm password shows "Passwords do not match." and does not create a row
- [ ] An email without `@` or a domain shows an error and does not create a row
- [ ] After a validation error, the name and email fields keep their entered values; both password fields are empty
- [ ] The confirm password value is never stored in the database
- [ ] Inserting a user with a SQL-injection string such as `' OR '1'='1` as the email does not break the query or alter other rows
- [ ] The app starts without errors and `/register`, `/login`, `/terms`, `/privacy` and `/` still load
- [ ] The placeholder routes `/logout`, `/profile`, `/expenses/add` still return their placeholder text
