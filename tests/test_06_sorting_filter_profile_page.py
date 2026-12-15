"""Tests for Step 6: sorting on /profile and /api/expenses.

Expected behaviour comes from .claude/specs/06-sorting-filter-profile-page.md.
Every test uses range=all so results do not depend on today's date.
"""
import re

import pytest

import database.db as db

DEMO_EMAIL = "demo@spendly.com"

SORT_KEYS = ["date_desc", "date_asc", "amount_desc", "amount_asc"]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _user_id(email=DEMO_EMAIL):
    conn = db.get_db()
    try:
        row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()
    return row["id"]


def _replace_expenses(user_id, rows):
    """Delete the user's expenses and insert rows of (description, amount, category, date)."""
    conn = db.get_db()
    try:
        conn.execute("DELETE FROM expenses WHERE user_id = ?", (user_id,))
        for description, amount, category, date_str in rows:
            conn.execute(
                "INSERT INTO expenses (user_id, amount, category, date, description) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, amount, category, date_str, description),
            )
        conn.commit()
    finally:
        conn.close()


def _all_expenses(user_id=None):
    conn = db.get_db()
    try:
        if user_id is None:
            rows = conn.execute(
                "SELECT id, user_id, amount, category, date, description FROM expenses ORDER BY id"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, user_id, amount, category, date, description FROM expenses "
                "WHERE user_id = ? ORDER BY id",
                (user_id,),
            ).fetchall()
    finally:
        conn.close()
    return [tuple(r) for r in rows]


def _listed_descriptions(response):
    """Descriptions in the Recent Transactions list, in page order."""
    html = response.get_data(as_text=True)
    return re.findall(r'<span class="expense-desc">(.*?)</span>', html, re.S)


# Distinct dates and amounts so each order is unambiguous.
BASIC_ROWS = [
    ("mid", 300.0, "Food", "2024-03-10"),
    ("old", 50.0, "Transport", "2024-01-05"),
    ("new", 120.0, "Bills", "2024-06-20"),
    ("big", 900.0, "Shopping", "2024-02-15"),
]
EXPECTED_BASIC = {
    "date_desc": ["new", "mid", "big", "old"],
    "date_asc": ["old", "big", "mid", "new"],
    "amount_desc": ["big", "mid", "new", "old"],
    "amount_asc": ["old", "new", "mid", "big"],
}


@pytest.fixture
def demo(client, login):
    """Logged-in demo user whose expenses are replaced by BASIC_ROWS."""
    login()
    uid = _user_id()
    _replace_expenses(uid, BASIC_ROWS)
    return uid


# --------------------------------------------------------------------------- #
# /profile ordering
# --------------------------------------------------------------------------- #
class TestProfileSortOrder:
    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_profile_sort_key_orders_list(self, client, demo, sort_key):
        response = client.get("/profile", query_string={"range": "all", "sort": sort_key})
        assert response.status_code == 200
        assert _listed_descriptions(response) == EXPECTED_BASIC[sort_key], (
            f"Wrong order for sort={sort_key}"
        )

    def test_profile_without_sort_is_newest_first(self, client, demo):
        response = client.get("/profile", query_string={"range": "all"})
        assert response.status_code == 200
        assert _listed_descriptions(response) == EXPECTED_BASIC["date_desc"]

    def test_profile_empty_sort_falls_back_to_newest_first(self, client, demo):
        response = client.get("/profile", query_string={"range": "all", "sort": ""})
        assert response.status_code == 200
        assert _listed_descriptions(response) == EXPECTED_BASIC["date_desc"]

    @pytest.mark.parametrize(
        "bad_value",
        [
            "bogus",
            "DATE_ASC",
            "amount",
            "date_asc ",
            "amount_desc; DROP TABLE expenses",
            "date_desc; DROP TABLE expenses",
            "1; DELETE FROM expenses--",
            "id",
            "date) --",
            "x" * 5000,
        ],
    )
    def test_profile_invalid_sort_falls_back_to_newest_first(self, client, demo, bad_value):
        response = client.get("/profile", query_string={"range": "all", "sort": bad_value})
        assert response.status_code == 200, "Invalid sort must not produce an error page"
        assert _listed_descriptions(response) == EXPECTED_BASIC["date_desc"]

    def test_profile_repeated_sort_param_does_not_error(self, client, demo):
        response = client.get("/profile?range=all&sort=amount_asc&sort=bogus")
        assert response.status_code == 200
        assert len(_listed_descriptions(response)) == len(BASIC_ROWS)

    def test_profile_same_date_ties_break_by_id_desc_for_newest_first(self, client, login):
        login()
        uid = _user_id()
        _replace_expenses(uid, [
            ("first", 10.0, "Food", "2024-05-01"),
            ("second", 20.0, "Food", "2024-05-01"),
            ("third", 30.0, "Food", "2024-05-01"),
        ])
        response = client.get("/profile", query_string={"range": "all", "sort": "date_desc"})
        assert _listed_descriptions(response) == ["third", "second", "first"]

    def test_profile_same_date_ties_break_by_id_asc_for_oldest_first(self, client, login):
        login()
        uid = _user_id()
        _replace_expenses(uid, [
            ("first", 10.0, "Food", "2024-05-01"),
            ("second", 20.0, "Food", "2024-05-01"),
            ("third", 30.0, "Food", "2024-05-01"),
        ])
        response = client.get("/profile", query_string={"range": "all", "sort": "date_asc"})
        assert _listed_descriptions(response) == ["first", "second", "third"]

    @pytest.mark.parametrize("sort_key", ["amount_desc", "amount_asc"])
    def test_profile_equal_amounts_break_by_newest_date(self, client, login, sort_key):
        login()
        uid = _user_id()
        _replace_expenses(uid, [
            ("older", 100.0, "Food", "2024-01-01"),
            ("newer", 100.0, "Food", "2024-04-01"),
            ("newest", 100.0, "Food", "2024-09-01"),
        ])
        response = client.get("/profile", query_string={"range": "all", "sort": sort_key})
        assert _listed_descriptions(response) == ["newest", "newer", "older"]

    def test_profile_amount_sort_is_numeric_not_text(self, client, login):
        login()
        uid = _user_id()
        _replace_expenses(uid, [
            ("nine", 9.0, "Food", "2024-01-01"),
            ("hundred", 100.0, "Food", "2024-01-02"),
            ("thousand", 1000.0, "Food", "2024-01-03"),
        ])
        response = client.get("/profile", query_string={"range": "all", "sort": "amount_desc"})
        assert _listed_descriptions(response) == ["thousand", "hundred", "nine"]


# --------------------------------------------------------------------------- #
# Sort applied before the 10-row limit
# --------------------------------------------------------------------------- #
class TestSortBeforeLimit:
    @pytest.fixture
    def many(self, client, login):
        """15 expenses: amount rises with age so the newest rows are the cheapest."""
        login()
        uid = _user_id()
        rows = []
        for n in range(1, 16):
            # item-01 is the oldest and cheapest... item-15 is the newest and cheapest of none:
            # date rises with n, amount falls with n.
            rows.append((f"item-{n:02d}", float(1000 - n * 10), "Food", f"2024-01-{n:02d}"))
        _replace_expenses(uid, rows)
        return rows

    def test_highest_amount_shows_ten_largest_not_ten_newest(self, client, many):
        response = client.get("/profile", query_string={"range": "all", "sort": "amount_desc"})
        listed = _listed_descriptions(response)
        assert listed == [f"item-{n:02d}" for n in range(1, 11)], (
            "Top 10 by amount must be chosen before the limit"
        )

    def test_lowest_amount_shows_ten_smallest(self, client, many):
        response = client.get("/profile", query_string={"range": "all", "sort": "amount_asc"})
        listed = _listed_descriptions(response)
        assert listed == [f"item-{n:02d}" for n in range(15, 5, -1)]

    def test_oldest_first_shows_ten_oldest(self, client, many):
        response = client.get("/profile", query_string={"range": "all", "sort": "date_asc"})
        listed = _listed_descriptions(response)
        assert listed == [f"item-{n:02d}" for n in range(1, 11)]

    def test_newest_first_shows_ten_newest(self, client, many):
        response = client.get("/profile", query_string={"range": "all", "sort": "date_desc"})
        listed = _listed_descriptions(response)
        assert listed == [f"item-{n:02d}" for n in range(15, 5, -1)]

    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_heading_reports_latest_10_of_15_for_every_sort(self, client, many, sort_key):
        response = client.get("/profile", query_string={"range": "all", "sort": sort_key})
        html = response.get_data(as_text=True)
        assert "latest 10 of 15" in html, f"Heading missing count for sort={sort_key}"
        assert len(_listed_descriptions(response)) == 10

    def test_heading_has_no_count_when_ten_or_fewer(self, client, demo):
        response = client.get("/profile", query_string={"range": "all", "sort": "amount_desc"})
        heading = re.search(r'id="recent-title">(.*?)</h2>', response.get_data(as_text=True), re.S)
        assert heading and "latest" not in heading.group(1)


# --------------------------------------------------------------------------- #
# Combination with other filters
# --------------------------------------------------------------------------- #
class TestSortWithFilters:
    @pytest.fixture
    def filtered(self, client, login):
        login()
        uid = _user_id()
        _replace_expenses(uid, [
            ("f-low", 40.0, "Food", "2024-03-05"),
            ("f-high", 400.0, "Food", "2024-03-20"),
            ("f-mid", 150.0, "Food", "2024-03-12"),
            ("f-outside", 5.0, "Food", "2023-12-01"),
            ("t-high", 999.0, "Transport", "2024-03-15"),
        ])
        return uid

    def test_lowest_amount_with_category_and_range_shows_only_matches_in_order(
        self, client, filtered
    ):
        response = client.get("/profile", query_string={
            "sort": "amount_asc",
            "category": "Food",
            "from": "2024-03-01",
            "to": "2024-03-31",
        })
        assert response.status_code == 200
        assert _listed_descriptions(response) == ["f-low", "f-mid", "f-high"]

    def test_highest_amount_with_category_only(self, client, filtered):
        response = client.get("/profile", query_string={
            "range": "all", "sort": "amount_desc", "category": "Food",
        })
        assert _listed_descriptions(response) == ["f-high", "f-mid", "f-low", "f-outside"]

    def test_api_sort_with_category_and_range(self, client, filtered):
        response = client.get("/api/expenses", query_string={
            "sort": "date_asc",
            "category": "Food",
            "from": "2024-03-01",
            "to": "2024-03-31",
        })
        assert response.status_code == 200
        names = [e["description"] for e in response.get_json()["expenses"]]
        assert names == ["f-low", "f-mid", "f-high"]


# --------------------------------------------------------------------------- #
# Template: select control, period toggles, Apply form
# --------------------------------------------------------------------------- #
class TestSortControl:
    def test_filter_bar_has_labelled_sort_select_with_four_options(self, client, demo):
        html = client.get("/profile?range=all").get_data(as_text=True)
        assert 'name="sort"' in html, "Expected a sort field"
        assert "Sort by" in html
        for label in ["Newest first", "Oldest first", "Highest amount", "Lowest amount"]:
            assert label in html, f"Missing sort option label: {label}"
        for key in SORT_KEYS:
            assert f'value="{key}"' in html, f"Missing option value: {key}"

    def test_sort_select_is_inside_get_form_without_javascript(self, client, demo):
        html = client.get("/profile?range=all").get_data(as_text=True)
        form = re.search(r'<form[^>]*class="filter-form"[^>]*>(.*?)</form>', html, re.S)
        assert form, "Expected the filter form"
        assert 'method="get"' in form.group(0).lower()
        assert 'name="sort"' in form.group(1), "Sort must be part of the Apply form"
        assert "Apply" in form.group(1)

    def test_sort_select_uses_filter_field_and_label_classes(self, client, demo):
        html = client.get("/profile?range=all").get_data(as_text=True)
        assert re.search(
            r'class="filter-field"\s*>\s*<label class="filter-label"[^>]*>\s*Sort by', html
        ), "Sort select must be a labelled filter-field"

    def test_default_sort_option_is_preselected(self, client, demo):
        html = client.get("/profile?range=all").get_data(as_text=True)
        assert re.search(r'<option value="date_desc"\s+selected', html)

    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_current_sort_option_is_preselected(self, client, demo, sort_key):
        html = client.get("/profile", query_string={"range": "all", "sort": sort_key}).get_data(
            as_text=True
        )
        assert re.search(rf'<option value="{sort_key}"\s+selected', html), (
            f"{sort_key} should be pre-selected"
        )
        selected = re.findall(r'<option value="(\w+_(?:asc|desc))"\s+selected', html)
        assert selected == [sort_key], "Exactly one sort option must be selected"

    def test_invalid_sort_preselects_default(self, client, demo):
        html = client.get("/profile?range=all&sort=bogus").get_data(as_text=True)
        assert re.search(r'<option value="date_desc"\s+selected', html)
        assert not re.search(r'<option value="(?:date_asc|amount_desc|amount_asc)"\s+selected', html)

    @pytest.mark.parametrize("sort_key", ["date_asc", "amount_desc", "amount_asc"])
    def test_period_toggle_links_keep_current_sort(self, client, demo, sort_key):
        html = client.get("/profile", query_string={"sort": sort_key}).get_data(as_text=True)
        toggles = re.findall(r'<a href="([^"]+)" class="range-btn', html)
        assert len(toggles) == 2, "Expected This month and All time links"
        for href in toggles:
            assert f"sort={sort_key}" in href, f"Toggle link lost the sort: {href}"

    def test_period_toggle_links_keep_sort_and_category(self, client, demo):
        html = client.get(
            "/profile", query_string={"sort": "amount_asc", "category": "Food"}
        ).get_data(as_text=True)
        toggles = re.findall(r'<a href="([^"]+)" class="range-btn', html)
        for href in toggles:
            assert "sort=amount_asc" in href
            assert "category=Food" in href

    def test_apply_form_keeps_chosen_sort_via_get_round_trip(self, client, demo):
        # Simulate pressing Apply with "Highest amount" selected.
        response = client.get("/profile", query_string={
            "range": "all", "from": "", "to": "", "category": "", "sort": "amount_desc",
        })
        assert response.status_code == 200
        assert _listed_descriptions(response) == EXPECTED_BASIC["amount_desc"]
        assert re.search(r'<option value="amount_desc"\s+selected', response.get_data(as_text=True))

    def test_profile_list_shows_rupee_amounts_not_dollars(self, client, demo):
        html = client.get("/profile?range=all&sort=amount_desc").get_data(as_text=True)
        assert "₹" in html
        assert "$" not in html.split('class="expense-list"', 1)[1].split("</ul>", 1)[0]


# --------------------------------------------------------------------------- #
# /api/expenses
# --------------------------------------------------------------------------- #
class TestApiSort:
    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_api_sort_key_orders_expenses(self, client, demo, sort_key):
        response = client.get("/api/expenses", query_string={"range": "all", "sort": sort_key})
        assert response.status_code == 200
        names = [e["description"] for e in response.get_json()["expenses"]]
        assert names == EXPECTED_BASIC[sort_key]

    def test_api_default_sort_is_newest_first(self, client, demo):
        response = client.get("/api/expenses?range=all")
        names = [e["description"] for e in response.get_json()["expenses"]]
        assert names == EXPECTED_BASIC["date_desc"]

    @pytest.mark.parametrize(
        "bad_value", ["bogus", "", "AMOUNT_DESC", "amount_desc; DROP TABLE expenses", "1 OR 1=1"]
    )
    def test_api_invalid_sort_falls_back_to_newest_first(self, client, demo, bad_value):
        response = client.get("/api/expenses", query_string={"range": "all", "sort": bad_value})
        assert response.status_code == 200
        names = [e["description"] for e in response.get_json()["expenses"]]
        assert names == EXPECTED_BASIC["date_desc"]

    def test_api_amount_desc_returns_numeric_amounts_in_order(self, client, demo):
        response = client.get("/api/expenses?range=all&sort=amount_desc")
        assert response.is_json
        amounts = [e["amount"] for e in response.get_json()["expenses"]]
        assert all(isinstance(a, (int, float)) and not isinstance(a, bool) for a in amounts), (
            "Amounts must be JSON numbers"
        )
        assert amounts == sorted(amounts, reverse=True)
        assert amounts == [900.0, 300.0, 120.0, 50.0]

    def test_api_amount_asc_returns_ascending_amounts(self, client, demo):
        amounts = [
            e["amount"]
            for e in client.get("/api/expenses?range=all&sort=amount_asc").get_json()["expenses"]
        ]
        assert amounts == [50.0, 120.0, 300.0, 900.0]

    def test_api_sort_does_not_change_count_or_total(self, client, demo):
        results = [
            client.get("/api/expenses", query_string={"range": "all", "sort": k}).get_json()
            for k in SORT_KEYS
        ]
        for body in results:
            assert body["count"] == 4
            assert body["total"] == pytest.approx(1370.0)

    def test_api_response_never_contains_password_hash(self, client, demo):
        body = client.get("/api/expenses?range=all&sort=amount_desc").get_data(as_text=True)
        assert "password_hash" not in body
        assert "pbkdf2" not in body and "scrypt" not in body

    def test_api_without_session_returns_401_json(self, client):
        response = client.get("/api/expenses?sort=amount_desc")
        assert response.status_code == 401
        assert response.get_json() == {"error": "Not logged in."}

    @pytest.mark.parametrize("sort_key", SORT_KEYS + ["bogus"])
    def test_api_without_session_is_401_for_every_sort_value(self, client, sort_key):
        response = client.get("/api/expenses", query_string={"sort": sort_key})
        assert response.status_code == 401
        assert response.is_json

    def test_api_after_logout_returns_401(self, client, login):
        login()
        client.get("/logout")
        response = client.get("/api/expenses?sort=amount_asc")
        assert response.status_code == 401


# --------------------------------------------------------------------------- #
# Auth guard on /profile
# --------------------------------------------------------------------------- #
class TestProfileAuthGuard:
    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_profile_logged_out_redirects_to_login(self, client, sort_key):
        response = client.get("/profile", query_string={"sort": sort_key})
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


# --------------------------------------------------------------------------- #
# Data isolation
# --------------------------------------------------------------------------- #
class TestUserIsolation:
    @pytest.fixture
    def two_users(self, client, login, make_user):
        other_id = make_user("Other Person", "other@example.com", "password123")
        login()
        demo_id = _user_id()
        _replace_expenses(demo_id, [
            ("demo-small", 10.0, "Food", "2024-01-01"),
            ("demo-large", 20.0, "Food", "2024-02-01"),
        ])
        _replace_expenses(other_id, [
            ("other-huge", 99999.0, "Food", "2024-12-31"),
            ("other-tiny", 1.0, "Food", "2023-01-01"),
        ])
        return demo_id, other_id

    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_profile_shows_only_own_expenses_under_every_sort(self, client, two_users, sort_key):
        response = client.get("/profile", query_string={"range": "all", "sort": sort_key})
        listed = _listed_descriptions(response)
        assert sorted(listed) == ["demo-large", "demo-small"]
        assert not any(name.startswith("other-") for name in listed)

    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_api_shows_only_own_expenses_under_every_sort(self, client, two_users, sort_key):
        body = client.get("/api/expenses", query_string={"range": "all", "sort": sort_key}).get_json()
        names = [e["description"] for e in body["expenses"]]
        assert sorted(names) == ["demo-large", "demo-small"]
        assert body["count"] == 2

    def test_user_id_in_query_string_is_ignored(self, client, two_users):
        _, other_id = two_users
        response = client.get(
            "/api/expenses",
            query_string={"range": "all", "sort": "amount_desc", "user_id": other_id},
        )
        names = [e["description"] for e in response.get_json()["expenses"]]
        assert names == ["demo-large", "demo-small"]


# --------------------------------------------------------------------------- #
# DB side effects: sorting never writes
# --------------------------------------------------------------------------- #
class TestSortingDoesNotChangeData:
    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_profile_sort_leaves_expenses_unchanged(self, client, demo, sort_key):
        before = _all_expenses()
        client.get("/profile", query_string={"range": "all", "sort": sort_key})
        assert _all_expenses() == before

    @pytest.mark.parametrize("sort_key", SORT_KEYS)
    def test_api_sort_leaves_expenses_unchanged(self, client, demo, sort_key):
        before = _all_expenses()
        client.get("/api/expenses", query_string={"range": "all", "sort": sort_key})
        assert _all_expenses() == before

    @pytest.mark.parametrize(
        "payload",
        [
            "date_desc; DROP TABLE expenses",
            "date_desc; DELETE FROM expenses",
            "amount_asc, (SELECT password_hash FROM users)",
            "'; DROP TABLE users; --",
        ],
    )
    @pytest.mark.parametrize("path", ["/profile", "/api/expenses"])
    def test_malicious_sort_does_not_alter_database(self, client, demo, path, payload):
        before = _all_expenses()
        response = client.get(path, query_string={"range": "all", "sort": payload})
        assert response.status_code == 200
        assert _all_expenses() == before, "Malicious sort value changed the data"

        conn = db.get_db()
        try:
            tables = {
                r["name"]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            }
            users = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        finally:
            conn.close()
        assert {"users", "expenses"} <= tables
        assert users >= 1

    def test_malicious_sort_still_lists_newest_first(self, client, demo):
        response = client.get(
            "/profile", query_string={"range": "all", "sort": "date_desc; DROP TABLE expenses"}
        )
        assert _listed_descriptions(response) == EXPECTED_BASIC["date_desc"]

    def test_profile_page_does_not_expose_password_hash(self, client, demo):
        html = client.get("/profile?range=all&sort=amount_desc").get_data(as_text=True)
        assert "password_hash" not in html
        assert "pbkdf2:" not in html and "scrypt:" not in html


# --------------------------------------------------------------------------- #
# Query layer (structure only: public functions named in the spec)
# --------------------------------------------------------------------------- #
class TestQueryLayer:
    def test_sort_orders_maps_exactly_the_four_keys(self):
        from database import queries

        assert set(queries.SORT_ORDERS) == set(SORT_KEYS)

    def test_sort_labels_match_allowed_keys_in_order(self):
        from database import queries

        assert [key for key, _ in queries.SORT_LABELS] == SORT_KEYS

    @pytest.mark.parametrize("value", [None, "", "bogus", "date_desc; DROP TABLE expenses"])
    def test_build_expense_filters_invalid_sort_becomes_date_desc(self, value):
        from database import queries

        args = {} if value is None else {"sort": value}
        assert queries.build_expense_filters(args)["sort_key"] == "date_desc"

    @pytest.mark.parametrize("key", SORT_KEYS)
    def test_build_expense_filters_keeps_valid_sort(self, key):
        from database import queries

        assert queries.build_expense_filters({"sort": key})["sort_key"] == key

    def test_get_recent_expenses_default_matches_date_desc(self, client, demo):
        from database import queries

        default = queries.get_recent_expenses(demo, None, None)
        explicit = queries.get_recent_expenses(demo, None, None, sort_key="date_desc")
        assert [e["description"] for e in default] == EXPECTED_BASIC["date_desc"]
        assert default == explicit

    def test_get_recent_expenses_applies_sort_before_limit(self, client, login):
        from database import queries

        login()
        uid = _user_id()
        _replace_expenses(uid, [
            (f"r{n:02d}", float(n), "Food", f"2024-02-{n:02d}") for n in range(1, 13)
        ])
        top = queries.get_recent_expenses(uid, None, None, limit=10, sort_key="amount_desc")
        assert [e["amount"] for e in top] == [float(n) for n in range(12, 2, -1)]

    def test_get_filtered_expenses_without_sort_key_defaults_to_newest_first(self, client, demo):
        from database import queries

        filters = {"date_from": None, "date_to": None, "category": None}
        rows = queries.get_filtered_expenses(demo, filters)
        assert [e["description"] for e in rows] == EXPECTED_BASIC["date_desc"]
