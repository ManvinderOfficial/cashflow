import calendar
import re
from datetime import date
from datetime import datetime

from database.db import CATEGORIES, get_db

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


# Period plus an optional category. A NULL category means "all categories".
FILTER_WHERE = PERIOD_WHERE + " AND (? IS NULL OR category = ?)"

_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


def _filter_params(user_id, date_from, date_to, category):
    return [user_id, date_from, date_from, date_to, date_to, category, category]


def _parse_date(value):
    """Return value if it is a valid YYYY-MM-DD string, else None."""
    if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


def get_user_profile(user_id):
    """Return name, email, initials and member_since for the user, or None."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, created_at, profile_picture FROM users WHERE id = ?",
            (user_id,),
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
        "profile_picture": row["profile_picture"],
    }


def get_summary_stats(user_id, date_from, date_to, category=None):
    """Return total (float), count and top_category for the period."""
    params = _filter_params(user_id, date_from, date_to, category)
    conn = get_db()
    try:
        totals = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS count "
            "FROM expenses WHERE " + FILTER_WHERE,
            params,
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE " + FILTER_WHERE + " "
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


def get_category_breakdown(user_id, date_from, date_to, category=None):
    """Return categories with spend, largest first, as name, amount and exact share."""
    params = _filter_params(user_id, date_from, date_to, category)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, SUM(amount) AS amount FROM expenses WHERE " + FILTER_WHERE + " "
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


def _fetch_expenses(user_id, date_from, date_to, category, limit):
    """Return expense rows for the filters, newest first. limit None means no limit."""
    params = _filter_params(user_id, date_from, date_to, category)
    params.append(-1 if limit is None else limit)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount FROM expenses "
            "WHERE " + FILTER_WHERE + " ORDER BY date DESC, id DESC LIMIT ?",
            params,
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


def get_recent_expenses(user_id, date_from, date_to, limit=10, category=None):
    """Return the latest expenses in the period, newest first."""
    return _fetch_expenses(user_id, date_from, date_to, category, limit)


def build_expense_filters(args):
    """Turn request args (MultiDict or dict) into a validated filter dict.

    Invalid input is dropped, never raised. "from" and "to" are used only when
    both are valid dates and from <= to; then range_key is "custom".
    """
    date_from = _parse_date(args.get("from"))
    date_to = _parse_date(args.get("to"))

    if date_from and date_to and date_from <= date_to:
        range_key = "custom"
    else:
        range_key = "all" if args.get("range") == "all" else "month"
        date_from, date_to = get_date_range(range_key)

    category = args.get("category")
    if category not in CATEGORIES:
        category = None

    return {
        "range_key": range_key,
        "date_from": date_from,
        "date_to": date_to,
        "category": category,
    }


def get_filtered_expenses(user_id, filters, limit=None):
    """Return expenses matching the filters, newest first. limit None means all rows."""
    return _fetch_expenses(
        user_id, filters["date_from"], filters["date_to"], filters["category"], limit
    )


def get_filtered_total(user_id, filters):
    """Return {"total": float, "count": int} for the filters."""
    stats = get_summary_stats(
        user_id, filters["date_from"], filters["date_to"], filters["category"]
    )
    return {"total": stats["total"], "count": stats["count"]}
