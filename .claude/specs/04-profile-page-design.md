# Spec: Profile Page Design

## Overview
Step 4 replaces the `/profile` placeholder with the logged-in user's dashboard. The nav calls this page "Dashboard", so it is where a user lands after login. It shows real data from the `expenses` table for the signed-in user only: a greeting, summary stats (total spent, number of expenses, top category), a category breakdown with an interactive chart, and the latest expenses. A small date-range filter (the full current calendar month by default, or all time) controls the numbers. The page uses Spendly's existing look: warm paper background, dark ink, forest green accent, DM Serif Display for headings and large figures, and DM Sans for body text. It is the first page that reads expense data, so it also adds the query helpers that Steps 7–9 will reuse. Amounts are shown in ₹ (INR).

## Depends on
- Step 1 — Database setup (`get_db()`, `users` and `expenses` tables, seeded demo data).
- Step 2 — Registration (`users` rows with hashed passwords).
- Step 3 — Login and logout (`session["user_id"]`, `/logout`, navbar Log out link).

## Routes
- `GET /profile` — render the dashboard for the logged-in user. Accepts optional `?range=month|all` (default `month`). If not logged in, redirect to `/login` — logged-in
- `GET /expenses/add`, `GET /expenses/<id>/edit`, `GET /expenses/<id>/delete` — unchanged placeholders for Steps 7–9

## Database changes
No database changes. Reuse the existing `users` and `expenses` tables. All reads filter by `user_id = session["user_id"]`.

## Templates
- **Create:**
  - `templates/profile.html` — extends `base.html`; the dashboard layout described below.
- **Modify:**
  - `templates/base.html` — no structural change expected. If the page needs Lucide icons, use inline SVG macros on the profile page instead of adding a third-party script to the shared layout.

## Files to change
- `app.py`
  - Replace the `/profile` placeholder body with a real view. Keep the route path and function name.
  - The view reads `session["user_id"]`; if missing, redirect to `/login`.
  - Parse `range` from `request.args`; anything other than `all` falls back to `month`.
  - Call the query helpers below and pass `user`, `stats`, `categories`, `expenses`, `range` to the template.
  - Keep `/expenses/...` placeholders unchanged.
- `static/css/style.css` — only add tokens if a required one is missing from `:root`. Do not hardcode hex values in rules.

## Files to create
- `database/queries.py` — read-only query helpers, all parameterised:
  - `get_user_profile(user_id)` — `name`, `email`, `initials`, `member_since`.
  - `get_summary_stats(user_id, date_from, date_to)` — `total` (float), `count`, `top_category` (name, or an em dash when there are no expenses).
  - `get_category_breakdown(user_id, date_from, date_to)` — list of `name`, `amount`, `percent` for each category with spend, largest first.
  - `get_recent_expenses(user_id, date_from, date_to, limit=10)` — latest expenses in range: `id`, `date`, `description`, `category`, `amount`.
  - Date range helper: `month` → first to last day of the current calendar month; `all` → no bounds.
- `templates/profile.html` — the dashboard.
- `static/css/profile.css` — page-specific styles, loaded from the `head` block of `profile.html`.
- `static/js/profile.js` — chart and filter interactions, loaded from the `scripts` block.

## New dependencies
No new pip packages. The chart is drawn with inline SVG and a small amount of vanilla JavaScript, so the page has no third-party script for financial data.

## Page design
- **Header:** greeting ("Good morning, {first name}") in DM Serif Display, a short line with the email and "Member since", and the range toggle (This month / All time) as two buttons with `aria-pressed`.
- **Stat row:** three cards — Total spent, Expenses, Top category. Large figures in DM Serif Display, with tabular numerals.
- **Category breakdown:** a donut chart (inline SVG) beside a legend list. Each legend row shows the category icon, name, amount, and share. Hovering or focusing a legend row highlights its segment and shows its amount in the chart centre. Shares are calculated from the exact amounts; labels under 1% show "<1%".
- **Recent expenses:** a table or list of up to 10 rows: date, description, category pill, amount. Empty state: "No expenses in this period yet."
- **Category icons:** one outline icon per category (Food, Transport, Bills, Health, Entertainment, Shopping, Other), used in the legend and the category pills. Icons are inline SVG macros, 16px beside text and 20px in stat cards, `aria-hidden="true"`.
- **Colors:** category colors come from `--cat-*` tokens defined in `profile.css`. Each category must be distinguishable in the chart.
- **Responsive:** stat cards stack on narrow screens; the chart and legend stack below 720px.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only — never build SQL with f-strings or `%` formatting
- Passwords hashed with werkzeug (no password handling on this page; do not expose `password_hash` in any template or query result)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Every query filters by the session's `user_id`; never accept a user id from the URL or form
- Use `--ink-muted` (not `--ink-faint`) for small text that people must read
- Show amounts with the ₹ symbol and Indian digit grouping; no USD
- The chart must work without JavaScript: the legend list and totals render server-side, and JavaScript only adds hover and focus highlighting
- Do not copy the gradients or glow from `analytics.css`
- Keep `/expenses/...` placeholders unchanged

## Definition of done
- [ ] Visiting `/profile` while logged out redirects to `/login`
- [ ] Logging in as `demo@spendly.com` / `demo123` lands on a real dashboard, not placeholder text
- [ ] The greeting uses the demo user's first name and the header shows their email and member-since date
- [ ] The stat cards match the seeded expenses for the current month (total of the 8 seeded amounts = ₹ 9,153.75 in the current month, 8 expenses, top category Food at ₹ 3,630.50)
- [ ] The category breakdown lists each category with spend, largest first, and the shares add up to about 100%
- [ ] Hovering or focusing a legend row highlights its chart segment; the page still shows the legend and totals with JavaScript disabled
- [ ] Switching to "All time" updates the numbers; switching back to "This month" restores them
- [ ] The recent expenses list shows up to 10 rows for the selected range, newest first
- [ ] A new user with no expenses sees the empty state and "₹ 0" totals with the top category shown as an em dash
- [ ] User A cannot see user B's expenses: `/profile` only ever shows the logged-in user's data
- [ ] Amounts display with ₹ and Indian digit grouping (e.g. ₹ 2,450.50)
- [ ] Each category has one icon, used in the legend and pills; icons are hidden from screen readers
- [ ] The page layout stacks correctly at 375px wide and 1280px wide
- [ ] Logging out and visiting `/profile` redirects to `/login`
- [ ] `/`, `/register`, `/login`, `/terms`, `/privacy` still load, and `/expenses/add` still returns its placeholder text
