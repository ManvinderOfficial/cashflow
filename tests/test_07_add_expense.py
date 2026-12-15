"""Tests for Step 7: add expense.

Expected behaviour comes from .claude/specs/07-add-expense.md.
"""
import re
from datetime import date, timedelta

import pytest

import database.db as db

DEMO_EMAIL = "demo@spendly.com"
VALID = {
    "amount": "249.50",
    "category": "Food",
    "date": "2020-06-15",
    "description": "Lunch",
}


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


def _expenses(user_id):
    conn = db.get_db()
    try:
        return conn.execute(
            "SELECT * FROM expenses WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
    finally:
        conn.close()


def _post(client, **overrides):
    data = {**VALID, **overrides}
    return client.post("/expenses/add", data=data)


def _count(user_id=None):
    conn = db.get_db()
    try:
        if user_id is None:
            return conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        return conn.execute(
            "SELECT COUNT(*) FROM expenses WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Access control
# --------------------------------------------------------------------------- #
def test_get_logged_out_redirects_to_login(client):
    response = client.get("/expenses/add")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_post_logged_out_redirects_and_inserts_nothing(client):
    before = _count()
    response = _post(client)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    assert _count() == before


# --------------------------------------------------------------------------- #
# GET form
# --------------------------------------------------------------------------- #
def test_get_logged_in_shows_form(client, login):
    login()
    response = client.get("/expenses/add")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for field in ('name="amount"', 'name="category"', 'name="date"', 'name="description"'):
        assert field in html


def test_get_prefills_today_and_lists_categories(client, login):
    login()
    html = client.get("/expenses/add").get_data(as_text=True)
    today = date.today().isoformat()
    assert f'value="{today}"' in html
    for category in db.CATEGORIES:
        assert f'value="{category}"' in html


# --------------------------------------------------------------------------- #
# Successful save
# --------------------------------------------------------------------------- #
def test_valid_post_redirects_to_profile_and_inserts_row(client, login):
    login()
    user_id = _user_id()
    before = _count(user_id)

    response = _post(client)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")
    assert _count(user_id) == before + 1
    row = _expenses(user_id)[-1]
    assert row["amount"] == 249.50
    assert row["category"] == "Food"
    assert row["date"] == "2020-06-15"
    assert row["description"] == "Lunch"


def test_new_expense_appears_on_profile(client, login):
    login()
    _post(client, description="Unique-marker-xyz")
    html = client.get("/profile?range=all").get_data(as_text=True)
    assert "Unique-marker-xyz" in html
    assert "₹ 249.50" in html


def test_empty_description_stored_as_null(client, login):
    login()
    _post(client, description="   ")
    row = _expenses(_user_id())[-1]
    assert row["description"] is None


def test_amount_is_rounded_to_two_decimals(client, login):
    login()
    _post(client, amount="10.456")
    row = _expenses(_user_id())[-1]
    assert row["amount"] == 10.46


def test_boundary_amounts_accepted(client, login):
    login()
    user_id = _user_id()
    before = _count(user_id)
    _post(client, amount="0.01")
    _post(client, amount="1000000")
    assert _count(user_id) == before + 2


# --------------------------------------------------------------------------- #
# Validation: rejected input inserts nothing
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"amount": "0"}, "Amount must be a number"),
        ({"amount": "-5"}, "Amount must be a number"),
        ({"amount": "abc"}, "Amount must be a number"),
        ({"amount": "nan"}, "Amount must be a number"),
        ({"amount": "inf"}, "Amount must be a number"),
        ({"amount": "1000001"}, "Amount must be a number"),
        ({"category": "Bogus"}, "Please choose a valid category."),
        ({"date": "2999-01-01"}, "Date must be a valid date"),
        ({"date": "15/06/2020"}, "Date must be a valid date"),
        ({"date": "2020-13-01"}, "Date must be a valid date"),
        ({"description": "x" * 201}, "Description must be 200 characters or fewer."),
    ],
)
def test_invalid_input_shows_error_and_inserts_nothing(client, login, overrides, message):
    login()
    before = _count()
    response = _post(client, **overrides)
    assert response.status_code == 200
    assert message in response.get_data(as_text=True)
    assert _count() == before


def test_missing_required_field_shows_error(client, login):
    login()
    before = _count()
    response = client.post(
        "/expenses/add", data={"amount": "", "category": "Food", "date": "2020-06-15"}
    )
    assert response.status_code == 200
    assert "All fields except description are required." in response.get_data(as_text=True)
    assert _count() == before


def test_today_is_accepted(client, login):
    login()
    user_id = _user_id()
    before = _count(user_id)
    response = _post(client, date=date.today().isoformat())
    assert response.status_code == 302
    assert _count(user_id) == before + 1


def test_yesterday_is_accepted(client, login):
    login()
    user_id = _user_id()
    before = _count(user_id)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    _post(client, date=yesterday)
    assert _count(user_id) == before + 1


def test_error_keeps_submitted_values(client, login):
    login()
    response = _post(client, amount="0", description="Keep me")
    html = response.get_data(as_text=True)
    assert 'value="Keep me"' in html
    assert 'value="0"' in html
    assert re.search(r'<option value="Food"\s+selected>', html)


# --------------------------------------------------------------------------- #
# Isolation
# --------------------------------------------------------------------------- #
def test_expense_belongs_only_to_logged_in_user(client, login, make_user):
    make_user("Other Person", "other@example.com", "password123")
    login()
    _post(client, description="Demo-only-marker")

    client.get("/logout")
    login("other@example.com", "password123")
    html = client.get("/profile?range=all").get_data(as_text=True)
    assert "Demo-only-marker" not in html


# --------------------------------------------------------------------------- #
# Neighbouring placeholders stay untouched
# --------------------------------------------------------------------------- #
def test_edit_placeholder_unchanged(client):
    response = client.get("/expenses/1/edit")
    assert "coming in Step 8" in response.get_data(as_text=True)


def test_delete_placeholder_unchanged(client):
    response = client.get("/expenses/1/delete")
    assert "coming in Step 9" in response.get_data(as_text=True)
