# Spec: Sorting Filter for Profile Page

## Overview
Step 6 lets the signed-in user choose how the expense list on `/profile` is ordered. Today the list is always newest first. This step adds a sort control with four options: newest first, oldest first, highest amount first and lowest amount first. The sort is a query parameter on the existing `/profile` route and the `/api/expenses` JSON endpoint, so it combines with the `range`, `from`, `to` and `category` filters from Step 5. It exists at this stage because Step 5 gave the user a way to narrow the list; sorting is the next step that makes the narrowed list useful. Amounts stay in ₹ (INR).

## Depends on
- Step 1 — Database setup (`expenses` table with `date`, `amount`, `id`).
- Step 3 — Login and logout (`session["user_id"]`, login redirect).
- Step 4 — Profile page design (`/profile`, the "Recent Transactions" list).
- Step 5 — Backend routes: profile picture and filters (`build_expense_filters`, `get_filtered_expenses`, the filter form and `/api/expenses`).

## Routes
- `GET /profile` — existing route, extended. Accepts `sort=date_desc|date_asc|amount_desc|amount_asc`. Any other value, or a missing value, falls back to `date_desc`. Logged-in.
- `GET /api/expenses` — existing route, extended. Accepts the same `sort` parameter and returns the rows in that order. Logged-in.

No new routes. Do not create parallel versions of `/profile` or `/api/expenses`.

## Database changes
No database changes. Sorting uses existing columns (`date`, `amount`, `id`) on the existing `expenses` table. The `idx_expenses_user_date` index from Step 5 is not changed.

## Templates
- **Create:** none.
- **Modify:**
  - `templates/partials/_filters.html` — add a `<select name="sort">` with the four options, pre-selected from the current sort, inside the existing filter form (it is submitted with Apply). Add a hidden input `sort` to the form only if it is not already a field, so Apply keeps the chosen sort. The sort select must be a labelled field using the existing `filter-field` and `filter-label` classes.
  - `templates/profile.html` — the period toggle links ("This month", "All time") must keep the current `sort` value, the same way they already keep `category`. The Recent Transactions heading and list are unchanged apart from receiving the sorted rows.
  - `static/css/profile-filters.css` — only if the new select needs layout that the existing `.filter-field` class does not give. Use CSS variables only.

## Files to change
- `database/queries.py` — add a `SORT_ORDERS` mapping from the four allowed keys to fixed `ORDER BY` clauses. Add `sort_key` to the dict returned by `build_expense_filters` (invalid values become `date_desc`). Make `_fetch_expenses` take the sort key and apply it before the `LIMIT`, so the top-10 list is the top 10 under the chosen sort, not the first 10 newest rows re-sorted.
- `database/queries.py` — `get_recent_expenses` and `get_filtered_expenses` pass the sort key through. Their existing signatures keep working when no sort is given (default `date_desc`).
- `app.py` — `_profile_context` includes `sort_key` and `sort_options` (the four keys with their labels) in the template context and passes the sort key to `get_recent_expenses`. `/api/expenses` already uses `build_expense_filters`, so it picks up the sort with no new parsing.
- `templates/partials/_filters.html` — sort select (see Templates).
- `templates/profile.html` — keep `sort` in the period toggle links.

## Files to create
- None.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only. The sort key from the request must never be placed into SQL. Map it to a fixed `ORDER BY` string from the `SORT_ORDERS` dict; anything not in the dict falls back to `date_desc`. Do not build the `ORDER BY` from request text with f-strings, `%` formatting or concatenation.
- Every tie-breaker keeps the list stable: `date DESC, id DESC` for the date sorts, `amount DESC, date DESC, id DESC` and `amount ASC, date DESC, id DESC` for the amount sorts.
- Passwords hashed with werkzeug (no password handling in this step; do not expose `password_hash` in any template, JSON response or query result)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Every query filters by the session's `user_id`; never accept a user id from the URL, form or JSON body.
- The sort is applied before `LIMIT`, so the list shown is correct for the chosen sort.
- The sort control is a plain GET form field. The profile page must work with JavaScript disabled, and the sort must take effect after pressing Apply with no JavaScript.
- Invalid or unknown `sort` values are ignored, not raised as errors.
- Error messages on forms use the existing `error` variable pattern in templates. Do not add a new error mechanism.
- `/api/expenses` returns JSON only; amounts stay numbers, and the response never includes `password_hash`.
- Keep `/expenses/...` placeholders unchanged.

## Definition of done
- [ ] Opening `/profile` while logged in shows the Recent Transactions list in newest-first order, the same as before this step.
- [ ] The filter bar shows a "Sort by" select with four options: Newest first, Oldest first, Highest amount, Lowest amount. The current choice is pre-selected.
- [ ] Choosing "Oldest first" and pressing Apply reloads `/profile?sort=date_asc` and lists the rows oldest first.
- [ ] Choosing "Highest amount" and pressing Apply lists rows from largest to smallest amount.
- [ ] Choosing "Lowest amount" and pressing Apply lists rows from smallest to largest amount.
- [ ] With more than 10 expenses in the period, "Highest amount" shows the 10 largest amounts, not the 10 newest rows re-sorted. The heading still reads "latest 10 of N" when the count is higher.
- [ ] The sort survives the other filters: a sort of "Lowest amount" combined with a category and a From/To range shows only matching rows, in the chosen order.
- [ ] Clicking "This month" or "All time" keeps the currently selected sort.
- [ ] Pressing Apply on the filter form keeps the selected sort.
- [ ] `/profile?sort=bogus` shows the list in newest-first order and does not return an error page.
- [ ] `/profile?sort=date_desc; DROP TABLE expenses` does not change the database and shows the newest-first list.
- [ ] `GET /api/expenses?sort=amount_desc` (while logged in) returns JSON with `expenses` in highest-amount order, and `amount` values are numbers.
- [ ] `GET /api/expenses?sort=amount_desc` with no session returns `401` with `{"error": "Not logged in."}`.
- [ ] A user only ever sees their own expenses under every sort option.
- [ ] With JavaScript disabled, every sort option works through the Apply button.
- [ ] No hex colour values were added to the CSS changed in this step.
