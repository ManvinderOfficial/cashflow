---
name: spendly-profile-ui
description: Build, redesign or polish Spendly's profile page (/profile, shown as Dashboard in the nav) with interactive charts, icons and real data. Use for any visual or interaction change to that page.
---

# Spendly Profile UI

Make Spendly's `/profile` page feel like an advanced, carefully designed finance product while still clearly being Spendly. The navigation calls this page "Dashboard", so treat "dashboard" requests as this page unless the user means something new.

For this page, these instructions take priority over the general `spendly-ui-designer` defaults, such as its gray and indigo palette. Spendly already has its own look.

## How to work

Edit the project files directly. Do not only paste code into the chat.

1. Read the files below.
2. Give a short plan of 3 to 5 bullets: layout, main interaction, and files to change.
3. Build it without waiting for approval, unless the user asked to see the plan first or the request needs new data, a new route or a new package.
4. Check it as described at the end.

If the user gives a direction, such as "bolder", "simpler" or "only the header", follow it over the suggested design below and leave the rest of the page alone. With no direction, redesign the full page.

## Read first

The notes below describe the repo when this skill was written. The code wins if it has changed. Read:

- `CLAUDE.md`
- `templates/base.html`, `templates/profile.html`
- `static/css/style.css`, `static/css/profile.css`
- the `profile()` route in `app.py`, and `database/queries.py`
- tests that request `/profile`, especially `tests/test_06_date_filter_profile.py` and `tests/test_delete_expense.py`

`CLAUDE.md` may still list `/profile` and the expense routes as stubs, and `database/db.py` as empty. Check `app.py`: if the routes are implemented, that note is out of date and should not stop the work.

Run the tests before changing anything, so existing failures are not confused with new ones.

## Spendly's look

Warm paper, dark ink, forest green and serif display type. It reads like a well-kept ledger, not a generic SaaS dashboard.

- **Color:** use the tokens in `style.css`: `--paper`, `--paper-card`, `--ink` and its softer steps, `--accent` (green), `--accent-2` (ochre), `--danger`, `--border`. Category colors are `--cat-*` tokens in `profile.css`. If a new color is needed, define a token in `:root` and do not put hex values in rules or templates.
- **Type:** `--font-display` (DM Serif Display) for the name, headings and large figures. `--font-body` (DM Sans) for everything else. Use tabular numerals for amounts.
- **Surfaces:** white cards, a 1px border, `--radius-md`, and at most a very soft shadow.
- **Reuse:** `.btn-primary`, `.btn-ghost`, `.btn-delete`, `.form-input`, `.flash`, and the existing category styles.

Do not copy the gradients, blobs and glow from `analytics.css`. That is a one-off "coming soon" screen.

`--ink-faint` is too pale for small text on light backgrounds. Use `--ink-muted` for anything people need to read. Check that category colors can be told apart in a chart, because some categories may share a token.

## The data available

| Variable | Contents |
|---|---|
| `user` | `name`, `email`, `initials`, `member_since` |
| `stats` | `total` (formatted string), `count`, `top_category` (an em dash when empty) |
| `expenses` | latest 10 in the period: `id`, `date`, `description`, `category`, `amount` (formatted) |
| `categories` | `name`, `amount` (formatted), `percent` (integers totalling 100) |
| `date_from`, `date_to`, `presets` | the active range and preset ranges |

Details that are easy to miss:

- `expenses` holds at most 10 rows while `stats.count` covers the whole period. Search or filtering in the browser covers only those rows, so label it that way, such as "Latest 10 of 42".
- The date filter applies only when both dates are present.
- `description` can be `None`. Show a fallback, not the word "None".
- `percent` is rounded down, then every leftover point goes to the largest category, so that share can be several points too high. Calculate shares from `cat.amount` and `stats.total` (strip the commas first). Use the exact value for the chart and a rounded label, with "<1%" for tiny shares. Rounded labels may not add up to exactly 100.
- `initials` has one letter per word, so limit it to two in the avatar.

Spendly stores expenses only. Do not invent income, balance, savings, budgets, trends or an avatar photo. If a new figure would help and can be calculated from expenses, a parameterized helper in `database/queries.py` is the right place, but check with the user before widening a visual request into backend work.

## Page design

Keep every current capability: identity, add expense, presets, custom dates, three stats, transactions with edit and delete, and the category breakdown.

Build the page around one memorable element: an **interactive spending breakdown**. A donut and its category list act as one control. Pointing at or focusing a category highlights its slice and shows its share. Selecting it filters the visible transactions. Keep everything around it calm.

Other interactions worth having:

- Search within the visible transactions, with a result count and a clear empty message
- A styled `<dialog>` for delete, naming the expense. Submit the existing POST form when confirmed
- Custom dates that cannot be submitted half-filled or reversed
- Short transitions, turned off under `prefers-reduced-motion`

The page must still show all its data and support date filtering, adding, editing and deleting if JavaScript fails. Hide script-only controls until the script starts.

## Icons

Use Lucide-style outline shapes at one stroke width, sized 16px beside text and 20px in stat tiles. Give each category one icon and use it everywhere.

If `base.html` already loads Lucide, use `data-lucide`. Otherwise put the few needed shapes in a Jinja macro as inline SVG. This avoids a third-party script on a page with financial data, and icons that appear late.

Mark decorative icons `aria-hidden="true"`. Give icon-only buttons an accessible name that includes the item, such as "Edit Electricity bill".

## Code rules

- Flask, Jinja2, plain CSS and plain JavaScript. No new packages or frameworks.
- Extend `base.html` and use `url_for()` for every internal link.
- Put styles in `static/css/profile.css` and behavior in `static/js/profile.js`, loaded from the `scripts` block.
- No inline styles. Use SVG attributes for values from data, such as `pathLength="100"` with `stroke-dasharray` for donut slices.
- Always use ₹.

The tests read the HTML as text, which restricts the markup:

- Keep `class="stat-value"` as the last attribute, with the transaction count directly inside.
- Keep the preset label within a few characters of `filter-preset-btn--active`. Do not put an icon between them.
- Keep the plain text `Delete` directly inside an element in each delete button, visually hidden if the button shows only an icon. Keep the `confirm()` handler on the form as the fallback, and let the script replace it with the dialog.
- Do not print categories that have no spending in the period, even in hidden markup or a filter menu.
- Keep the text "No expenses found for this period."
- Keep dollar signs out of the page, including inline script. An external script is fine.

If a test blocks a worthwhile change, explain that to the user. Do not weaken the test.

## Check the result

1. Run the full test suite and compare it with the first run.
2. Open the page at about 1280px and 390px wide. The page itself must not scroll sideways. On phones, turn table rows into stacked entries: description and amount on the first line, date and actions on the second. Also check for sideways scrolling at 320px.
3. Look at these cases: a new user with no expenses, an empty date range, one category at 100%, a missing description, and a long name and email.
4. Use the filters, search, date form and delete dialog by keyboard. Check cancel as well as confirm.
5. Use a copy or temporary database. The repo includes `.db` files, and testing should not change them.

Finish with the files changed, what was checked, and any problem found outside this page. Do not quietly fix unrelated screens.

`base.html` hides its navigation links on phones, including Sign out. Until that is fixed, offer Sign out on this page at that width.