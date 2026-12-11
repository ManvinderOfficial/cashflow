import calendar
from datetime import date
from datetime import datetime

from database.db import get_db

EM_DASH = "—"


def format_inr(amount):
    """Format a number as ₹ with Indian digit grouping, e.g. ₹ 12,34,567.00."""
    amount = round(float(amount or 0), 2)
    sign = "-" if amount < 0 else ""
    whole, frac = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"₹ {sign}{whole}.{frac}"


def get_date_range(range_key):
    """Return (date_from, date_to) as YYYY-MM-DD strings.

    "all" gives (None, None). Anything else means the full current calendar month.
    """
    if range_key == "all":
        return None, None
    today = date.today()
    last_day = calendar.monthrange(today.year, today.month)[1]
    return (
        today.replace(day=1).isoformat(),
        today.replace(day=last_day).isoformat(),
    )


# One constant WHERE clause shared by every period query. A NULL date bound
# means "no bound", so the SQL text never changes and every value is a parameter.
PERIOD_WHERE = (
    "user_id = ? "
    "AND (? IS NULL OR date >= ?) "
    "AND (? IS NULL OR date <= ?)"
)


def _period_params(user_id, date_from, date_to):
    return [user_id, date_from, date_from, date_to, date_to]


def get_user_profile(user_id):
    """Return name, email, initials and member_since for the user, or None."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    words = row["name"].split()
    initials = "".join(word[0] for word in words[:2]).upper() or "?"

    try:
        member_since = datetime.strptime(
            row["created_at"], "%Y-%m-%d %H:%M:%S"
        ).strftime("%B %Y")
    except (TypeError, ValueError):
        member_since = EM_DASH

    return {
        "name": row["name"],
        "email": row["email"],
        "initials": initials,
        "member_since": member_since,
    }


def get_summary_stats(user_id, date_from, date_to):
    """Return total (float), count and top_category for the period."""
    params = _period_params(user_id, date_from, date_to)
    conn = get_db()
    try:
        totals = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS count "
            "FROM expenses WHERE " + PERIOD_WHERE,
            params,
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE " + PERIOD_WHERE + " "
            "GROUP BY category ORDER BY SUM(amount) DESC, category ASC LIMIT 1",
            params,
        ).fetchone()
    finally:
        conn.close()

    return {
        "total": float(totals["total"]),
        "count": totals["count"],
        "top_category": top["category"] if top else EM_DASH,
    }


def get_category_breakdown(user_id, date_from, date_to):
    """Return categories with spend, largest first, as name, amount and exact share."""
    params = _period_params(user_id, date_from, date_to)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, SUM(amount) AS amount FROM expenses WHERE " + PERIOD_WHERE + " "
            "GROUP BY category HAVING SUM(amount) > 0 "
            "ORDER BY amount DESC, category ASC",
            params,
        ).fetchall()
    finally:
        conn.close()

    total = sum(row["amount"] for row in rows)
    return [
        {
            "name": row["category"],
            "amount": float(row["amount"]),
            "share": (row["amount"] / total) if total else 0.0,
        }
        for row in rows
    ]


def get_recent_expenses(user_id, date_from, date_to, limit=10):
    """Return the latest expenses in the period, newest first."""
    params = _period_params(user_id, date_from, date_to)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount FROM expenses "
            "WHERE " + PERIOD_WHERE + " ORDER BY date DESC, id DESC LIMIT ?",
            params + [limit],
        ).fetchall()
    finally:
        conn.close()

    expenses = []
    for row in rows:
        item = dict(row)
        item["date_label"] = datetime.strptime(item["date"], "%Y-%m-%d").strftime(
            "%d %b %Y"
        )
        expenses.append(item)
    return expenses
