# Spec: Add Expense

## Overview
Step 7 lets a signed-in user record a new expense. Until now `/expenses/add` is a placeholder string and the only expenses in the database come from seed data. This step adds a form (GET) and a save handler (POST) on the existing `/expenses/add` route. A valid submission inserts one row into `expenses` for the current user and redirects to `/profile`, where the new expense appears in Recent Transactions. It exists at this stage because the profile, filters and sorting from Steps 4–6 all read from `expenses`, and without a way to add rows the user cannot see them change. Amounts are entered and shown in ₹ (INR).

## Depends on
- Step 1 — Database setup (`expenses` table, `get_db()`, `CATEGORIES` in `database/db.py`).
- Step 3 — Login and logout (`session["user_id"]`, login redirect).
- Step 4 — Profile page design (`/profile` is the redirect target and shows the new row).
- Step 5 — Backend routes and filters (the expense list the new row appears in).

## Routes
- `GET /expenses/add` — show the add-expense form. Replaces the placeholder string. Logged-in.
- `POST /expenses/add` — validate the form, insert the expense for `session["user_id"]`, redirect to `/profile` on success. On error, re-render the form with the error and the submitted values. Logged-in.

Logged-out requests to either method redirect to `/login`. Do not add `/expenses/add` as a second route or a parallel view; replace the existing placeholder function.

Edit (`/expenses/<id>/edit`) and delete (`/expenses/<id>/delete`) stay placeholders and are out of scope.

## Database changes
No schema changes. Add one helper `create_expense(user_id, amount, category, date, description)` to `database/db.py`, next to `create_user`. It uses `get_db()`, a parameterised `INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)`, commits, and returns the new row id. `description` may be `None`.

## Templates
- **Create:**
  - `templates/add_expense.html` — extends `base.html`. Page-specific CSS goes in the `head` block. Contains the form: `amount` (number, step 0.01, min 0.01, required), `category` (select built from `CATEGORIES`, required), `date` (date input, required, defaults to today's date on GET and keeps the submitted value on error), `description` (text, optional, max 200 characters). Shows an error message block when `error` is set.
- **Modify:**
  - `templates/base.html` — none expected. Only touch if the navbar needs a link to Add Expense; if so, add it and keep the existing link style.

## Files to change
- `app.py` — replace the `add_expense` placeholder with a real view handling GET and POST (`methods=["GET", "POST"]`). Import `create_expense` from `database.db`. Use the existing login check pattern from `profile()`.
- `database/db.py` — add `create_expense(...)`.

## Files to create
- `templates/add_expense.html`
- `static/css/add-expense.css` — only if the form needs layout that `style.css` does not already give. Use CSS variables only.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs.
- Parameterised queries only. Never build SQL with f-strings or string concatenation.
- Passwords hashed with werkzeug. (Not used in this step, but do not store any credential-like data.)
- Use CSS variables — never hardcode hex values.
- All templates extend `base.html`.
- Server-side validation is required; HTML `required`/`min` attributes are only a convenience.
- Validation rules, applied in order, returning the form with a message:
  - All of `amount`, `category`, `date` are required. Message: "All fields except description are required."
  - `amount` must parse as a number greater than 0 and no more than 1,000,000. Message: "Amount must be a number between 0.01 and 1,000,000."
  - `category` must be one of `CATEGORIES`. Message: "Please choose a valid category."
  - `date` must be in `YYYY-MM-DD` format and must not be in the future. Message: "Date must be a valid date that is not in the future."
  - `description` is optional; strip whitespace; store `None` if empty; reject over 200 characters. Message: "Description must be 200 characters or fewer."
- Round `amount` to 2 decimal places before insert.
- Show amounts with the existing `format_inr` helper, not a new formatter.
- Do not change the `/profile` or `/api/expenses` behaviour.

## Definition of done
- [ ] `GET /expenses/add` while logged out redirects to `/login`.
- [ ] `GET /expenses/add` while logged in returns 200 and shows the form with all four fields; `date` is pre-filled with today's date; `category` lists the seven `CATEGORIES`.
- [ ] Submitting a valid form (amount `249.50`, category `Food`, date a past date, description `Lunch`) redirects to `/profile`, and the new expense appears in Recent Transactions with ₹ formatting.
- [ ] Submitting without a description succeeds and stores no description (the row shows no description text).
- [ ] Amount `0`, a negative amount, or a non-number shows the amount error and does not insert a row.
- [ ] Amount above `1000000` shows the amount error and does not insert a row.
- [ ] A category not in the list (edit the form value in DevTools) shows the category error and does not insert a row.
- [ ] A future date shows the date error and does not insert a row.
- [ ] A description of 201 characters shows the description error and does not insert a row.
- [ ] After a validation error, the previously entered values are still in the form.
- [ ] The row is saved under the logged-in user only: logging in as a second user does not show the first user's new expense on their profile.
- [ ] `/expenses/<id>/edit` and `/expenses/<id>/delete` still return their placeholder strings.
- [ ] No hardcoded hex colours in the new template or CSS.
