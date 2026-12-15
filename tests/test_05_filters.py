"""Step 5 filters: build_expense_filters, /api/expenses and /profile filtering."""
import re

import pytest
from werkzeug.datastructures import MultiDict

import database.db as db
from database import queries
from database.db import CATEGORIES
DEMO_EMAIL = "demo@spendly.com"

OTHER_EMAIL = "other@spendly.com"
OTHER_PASSWORD = "password123"

# Fixed past dates for deterministic date-range checks.
MARCH_DATES = ["2025-03-05", "2025-03-20"]
APRIL_DATE = "2025-04-02"


def _demo_id():
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT id FROM users WHERE email = ?", (DEMO_EMAIL,)
        ).fetchone()["id"]
    finally:
        conn.close()


def _add_expenses(user_id, rows):
    """rows: iterable of (amount, category, date, description)."""
    conn = db.get_db()
    try:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [(user_id, *row) for row in rows],
        )
        conn.commit()
    finally:
        conn.close()


def _all_rows(user_id):
    conn = db.get_db()
    try:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT id, date, category, amount, description FROM expenses "
                "WHERE user_id = ?",
                (user_id,),
            ).fetchall()
        ]
    finally:
        conn.close()


def _seed_march_april(user_id):
    _add_expenses(
        user_id,
        [
            (100.0, "Food", MARCH_DATES[0], "March food"),
            (250.5, "Transport", MARCH_DATES[1], "March transport"),
            (40.0, "Food", APRIL_DATE, "April food"),
        ],
    )


# ------------------------------------------------------------------ #
# build_expense_filters                                               #
# ------------------------------------------------------------------ #

def test_valid_from_and_to_give_custom_range():
    filters = queries.build_expense_filters(
        MultiDict({"from": "2025-01-01", "to": "2025-01-31"})
    )
    assert filters == {
        "range_key": "custom",
        "date_from": "2025-01-01",
        "date_to": "2025-01-31",
        "category": None,
        "sort_key": "date_desc",
    }


def test_from_after_to_falls_back_to_month():
    filters = queries.build_expense_filters({"from": "2025-02-01", "to": "2025-01-01"})
    assert filters["range_key"] == "month"
    assert (filters["date_from"], filters["date_to"]) == queries.get_date_range("month")


def test_bad_date_falls_back_to_month():
    filters = queries.build_expense_filters({"from": "bad-date", "to": "2025-01-31"})
    assert filters["range_key"] == "month"
    assert (filters["date_from"], filters["date_to"]) == queries.get_date_range("month")


def test_impossible_calendar_date_is_dropped():
    filters = queries.build_expense_filters({"from": "2025-02-30", "to": "2025-03-01"})
    assert filters["range_key"] == "month"


def test_only_one_date_falls_back():
    filters = queries.build_expense_filters({"from": "2025-01-01"})
    assert filters["range_key"] == "month"
    assert (filters["date_from"], filters["date_to"]) == queries.get_date_range("month")


def test_range_all_gives_all_with_no_dates():
    filters = queries.build_expense_filters({"range": "all"})
    assert filters == {
        "range_key": "all",
        "date_from": None,
        "date_to": None,
        "category": None,
        "sort_key": "date_desc",
    }


def test_unknown_category_becomes_none():
    filters = queries.build_expense_filters({"category": "Nonsense"})
    assert filters["category"] is None


def test_valid_category_is_kept():
    filters = queries.build_expense_filters(MultiDict({"category": "Food"}))
    assert filters["category"] == "Food"


def test_category_match_is_exact():
    filters = queries.build_expense_filters({"category": "food"})
    assert filters["category"] is None


def test_empty_args_give_month():
    filters = queries.build_expense_filters({})
    assert filters["range_key"] == "month"
    assert (filters["date_from"], filters["date_to"]) == queries.get_date_range("month")
    assert filters["category"] is None


def test_every_category_in_list_is_accepted():
    for name in CATEGORIES:
        assert queries.build_expense_filters({"category": name})["category"] == name


# ------------------------------------------------------------------ #
# GET /api/expenses                                                   #
# ------------------------------------------------------------------ #

def test_api_logged_out_returns_401(client):
    response = client.get("/api/expenses")
    assert response.status_code == 401
    assert response.get_json() == {"error": "Not logged in."}


def test_api_lists_only_demo_expenses(client, login):
    login()
    data = client.get("/api/expenses?range=all").get_json()
    demo_id = _demo_id()
    rows = _all_rows(demo_id)
    assert data["count"] == len(rows)
    assert {e["id"] for e in data["expenses"]} == {r["id"] for r in rows}
    assert data["total"] == pytest.approx(sum(r["amount"] for r in rows))


def test_api_response_shape_and_types(client, login):
    login()
    response = client.get("/api/expenses?range=all")
    assert response.headers["Cache-Control"] == "no-store"
    data = response.get_json()
    assert set(data) == {"expenses", "count", "total"}
    assert data["expenses"], "seeded demo data should not be empty"
    for item in data["expenses"]:
        assert set(item) == {"id", "date", "description", "category", "amount"}
        assert isinstance(item["amount"], float)
    dates = [e["date"] for e in data["expenses"]]
    assert dates == sorted(dates, reverse=True)
    assert "password_hash" not in response.get_data(as_text=True)


def test_api_is_scoped_to_owner(client, login, make_user):
    other_id = make_user("Other Person", OTHER_EMAIL, OTHER_PASSWORD)
    _add_expenses(other_id, [(999.0, "Food", "2025-03-05", "Other secret")])
    demo_id = _demo_id()
    _add_expenses(demo_id, [(12.0, "Food", "2025-03-05", "Demo lunch")])

    login()
    demo_data = client.get("/api/expenses?range=all").get_json()
    assert "Other secret" not in [e["description"] for e in demo_data["expenses"]]
    assert "Demo lunch" in [e["description"] for e in demo_data["expenses"]]

    client.get("/logout")
    login(email=OTHER_EMAIL, password=OTHER_PASSWORD)
    other_data = client.get("/api/expenses?range=all").get_json()
    assert [e["description"] for e in other_data["expenses"]] == ["Other secret"]
    assert other_data["count"] == 1


def test_api_date_range_narrows(client, login):
    login()
    _seed_march_april(_demo_id())
    data = client.get("/api/expenses?from=2025-03-01&to=2025-03-31").get_json()
    assert data["count"] == 2
    assert {e["date"] for e in data["expenses"]} == set(MARCH_DATES)
    assert data["total"] == pytest.approx(350.5)


def test_api_category_narrows(client, login):
    login()
    _seed_march_april(_demo_id())
    data = client.get("/api/expenses?range=all&category=Food").get_json()
    assert {e["category"] for e in data["expenses"]} == {"Food"}
    assert data["count"] == len(data["expenses"])
    assert any(e["description"] == "April food" for e in data["expenses"])


def test_api_date_and_category_intersect(client, login):
    login()
    _seed_march_april(_demo_id())
    data = client.get(
        "/api/expenses?from=2025-03-01&to=2025-03-31&category=Food"
    ).get_json()
    assert [e["description"] for e in data["expenses"]] == ["March food"]
    assert data["total"] == pytest.approx(100.0)


def test_api_range_all_returns_all_seeded_rows(client, login):
    login()
    demo_id = _demo_id()
    data = client.get("/api/expenses?range=all").get_json()
    assert data["count"] == len(_all_rows(demo_id))
    assert len(data["expenses"]) == data["count"]


def test_api_from_after_to_ignores_dates(client, login):
    login()
    _seed_march_april(_demo_id())
    bad = client.get("/api/expenses?from=2025-04-01&to=2025-03-01").get_json()
    month = client.get("/api/expenses").get_json()
    assert bad == month


def test_api_bad_date_is_not_an_error(client, login):
    login()
    response = client.get("/api/expenses?from=bad-date&to=2025-03-31")
    assert response.status_code == 200
    assert response.get_json() == client.get("/api/expenses").get_json()


def test_api_unknown_category_is_ignored(client, login):
    login()
    _seed_march_april(_demo_id())
    response = client.get("/api/expenses?range=all&category=Nonsense")
    assert response.status_code == 200
    assert response.get_json()["count"] == len(_all_rows(_demo_id()))


def test_api_row_cap_is_500_but_count_is_full(client, login):
    login()
    demo_id = _demo_id()
    seeded = len(_all_rows(demo_id))
    _add_expenses(
        demo_id,
        [(1.0, "Other", "2025-05-01", f"bulk {i}") for i in range(510)],
    )
    data = client.get("/api/expenses?range=all").get_json()
    assert len(data["expenses"]) == 500
    assert data["count"] == 510 + seeded
    assert data["total"] == pytest.approx(sum(r["amount"] for r in _all_rows(demo_id)))


# ------------------------------------------------------------------ #
# GET /profile                                                        #
# ------------------------------------------------------------------ #

def _legend_names(html):
    return set(re.findall(r'class="legend-name">([^<]+)<', html))


def _recent_categories(html):
    return set(re.findall(r'<span class="pill cat-[a-z]+">(?:<svg.*?</svg>)?([A-Za-z]+)</span>', html, re.S))


def test_profile_range_all_is_200(client, login):
    login()
    response = client.get("/profile?range=all")
    assert response.status_code == 200


def test_profile_custom_dates_with_category_is_200(client, login):
    login()
    response = client.get("/profile?from=2025-03-01&to=2025-03-31&category=Food")
    assert response.status_code == 200


@pytest.mark.parametrize("query", ["range=month", "range=all"])
def test_profile_category_filters_breakdown_and_recent(client, login, query):
    login()
    _seed_march_april(_demo_id())
    html = client.get(f"/profile?{query}&category=Food").get_data(as_text=True)
    assert _legend_names(html) == {"Food"}
    assert _recent_categories(html) == {"Food"}


def test_profile_custom_dates_filter_recent_list(client, login):
    login()
    _seed_march_april(_demo_id())
    html = client.get("/profile?from=2025-03-01&to=2025-03-31").get_data(as_text=True)
    assert "March food" in html
    assert "March transport" in html
    assert "April food" not in html
    assert _legend_names(html) == {"Food", "Transport"}


def test_profile_no_matches_shows_empty_message(client, login):
    login()
    html = client.get(
        "/profile?from=2001-01-01&to=2001-01-31&category=Health"
    ).get_data(as_text=True)
    assert "No expenses found for this period." in html


def test_category_select_lists_only_categories_with_spend(client, login):
    login()
    html = client.get("/profile").get_data(as_text=True)
    select = re.search(r'<select[^>]*name="category"[^>]*>(.*?)</select>', html, re.S)
    assert select, "category select is missing"
    values = set(re.findall(r'<option value="([^"]*)"', select.group(1)))

    expected = {
        row["name"]
        for row in queries.get_category_breakdown(
            _demo_id(), *queries.get_date_range("month")
        )
    }
    assert values == {""} | expected


def test_category_select_keeps_selected_category(client, login):
    login()
    _seed_march_april(_demo_id())
    html = client.get("/profile?from=2025-03-01&to=2025-03-31&category=Health").get_data(
        as_text=True
    )
    select = re.search(r'<select[^>]*name="category"[^>]*>(.*?)</select>', html, re.S)
    assert '<option value="Health" selected>' in select.group(1)


def test_tab_links_keep_category(client, login):
    login()
    html = client.get("/profile?category=Food").get_data(as_text=True)
    match = re.search(r'href="([^"]*)"[^>]*>\s*All time', html)
    assert match, "All time link is missing"
    assert "category=Food" in match.group(1)
    month = re.search(r'href="([^"]*)"[^>]*>\s*This month', html)
    assert "category=Food" in month.group(1)


def test_profile_filter_form_has_no_inline_style_or_dollar(client, login):
    login()
    html = client.get("/profile").get_data(as_text=True)
    form = re.search(r'<form class="filter-form".*?</form>', html, re.S)
    assert form, "filter form is missing"
    assert "style=" not in form.group(0)
    assert "$" not in html
