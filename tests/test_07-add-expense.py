"""Tests for Step 7: Add Expense (GET/POST /expenses/add), based on the spec."""
import sqlite3
from datetime import date, timedelta

import pytest

import database.db as db
from database.db import CATEGORIES

URL = "/expenses/add"

MSG_REQUIRED = "All fields except description are required."
MSG_AMOUNT = "Amount must be a number between 0.01 and 1,000,000."
MSG_CATEGORY = "Please choose a valid category."
MSG_DATE = "Date must be a valid date that is not in the future."
MSG_DESC = "Description must be 200 characters or fewer."

ALL_MESSAGES = [MSG_REQUIRED, MSG_AMOUNT, MSG_CATEGORY, MSG_DATE, MSG_DESC]


def past_date(days=3):
    return (date.today() - timedelta(days=days)).isoformat()


def valid_form(**overrides):
    data = {
        "amount": "249.50",
        "category": "Food",
        "date": past_date(),
        "description": "Lunch",
    }
    data.update(overrides)
    return data


def _rows(sql="SELECT * FROM expenses", params=()):
    conn = sqlite3.connect(db.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def expense_count():
    return _rows("SELECT COUNT(*) AS c FROM expenses")[0]["c"]


def user_id_for(email):
    return _rows("SELECT id FROM users WHERE email = ?", (email,))[0]["id"]


@pytest.fixture
def auth(client, login):
    """Client logged in as the seeded demo user."""
    resp = login()
    assert resp.status_code in (200, 302)
    return client


def assert_rejected(client, data, message):
    before = expense_count()
    resp = client.post(URL, data=data)
    assert resp.status_code == 200, "Invalid submission should re-render the form"
    assert message.encode() in resp.data, f"Expected message: {message}"
    assert expense_count() == before, "No row should be inserted on validation error"
    return resp


class TestAuthGuard:
    def test_get_logged_out_redirects_to_login(self, client):
        resp = client.get(URL)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    def test_post_logged_out_redirects_to_login_and_inserts_nothing(self, client):
        before = expense_count()
        resp = client.post(URL, data=valid_form())
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]
        assert expense_count() == before


class TestGetForm:
    def test_get_logged_in_returns_200(self, auth):
        assert auth.get(URL).status_code == 200

    def test_get_shows_all_four_fields(self, auth):
        html = auth.get(URL).get_data(as_text=True)
        for field in ("amount", "category", "date", "description"):
            assert f'name="{field}"' in html, f"Missing field {field}"

    def test_get_date_prefilled_with_today(self, auth):
        html = auth.get(URL).get_data(as_text=True)
        assert date.today().isoformat() in html

    def test_get_category_lists_all_seven_categories(self, auth):
        html = auth.get(URL).get_data(as_text=True)
        assert len(CATEGORIES) == 7
        for cat in CATEGORIES:
            assert cat in html, f"Category {cat} missing from form"

    def test_get_shows_no_error_message(self, auth):
        html = auth.get(URL).get_data(as_text=True)
        for msg in ALL_MESSAGES:
            assert msg not in html


class TestHappyPath:
    def test_valid_post_redirects_to_profile(self, auth):
        resp = auth.post(URL, data=valid_form())
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/profile")

    def test_valid_post_inserts_one_row_with_values(self, auth):
        before = expense_count()
        auth.post(URL, data=valid_form(description="UniqueLunchXyz"))
        assert expense_count() == before + 1
        rows = _rows("SELECT * FROM expenses WHERE description = ?", ("UniqueLunchXyz",))
        assert len(rows) == 1
        row = rows[0]
        assert row["amount"] == pytest.approx(249.50)
        assert row["category"] == "Food"
        assert row["date"] == past_date()

    def test_row_saved_under_logged_in_user(self, auth):
        auth.post(URL, data=valid_form(description="OwnerCheckXyz"))
        row = _rows("SELECT user_id FROM expenses WHERE description = ?", ("OwnerCheckXyz",))[0]
        assert row["user_id"] == user_id_for("demo@spendly.com")

    def test_new_expense_appears_on_profile_with_inr(self, auth):
        auth.post(URL, data=valid_form(amount="249.50", description="ProfileVisibleXyz"))
        resp = auth.get("/profile")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "ProfileVisibleXyz" in html
        assert "₹" in html, "Amounts should be shown in INR"
        assert "249.50" in html

    def test_follow_redirect_lands_on_profile(self, auth):
        resp = auth.post(URL, data=valid_form(), follow_redirects=True)
        assert resp.status_code == 200
        assert b"Recent Transactions" in resp.data

    def test_today_is_accepted_as_date(self, auth):
        before = expense_count()
        resp = auth.post(URL, data=valid_form(date=date.today().isoformat()))
        assert resp.status_code == 302
        assert expense_count() == before + 1

    @pytest.mark.parametrize("category", CATEGORIES)
    def test_every_category_accepted(self, auth, category):
        before = expense_count()
        resp = auth.post(URL, data=valid_form(category=category))
        assert resp.status_code == 302
        assert expense_count() == before + 1

    def test_amount_upper_bound_1000000_accepted(self, auth):
        before = expense_count()
        resp = auth.post(URL, data=valid_form(amount="1000000"))
        assert resp.status_code == 302
        assert expense_count() == before + 1

    def test_amount_lower_bound_0_01_accepted(self, auth):
        before = expense_count()
        resp = auth.post(URL, data=valid_form(amount="0.01"))
        assert resp.status_code == 302
        assert expense_count() == before + 1


class TestDescription:
    @pytest.mark.parametrize("desc", ["", "   ", "\t \n"])
    def test_empty_or_whitespace_description_stored_as_null(self, auth, desc):
        before = expense_count()
        resp = auth.post(URL, data=valid_form(description=desc, amount="77.77"))
        assert resp.status_code == 302
        assert expense_count() == before + 1
        row = _rows("SELECT description FROM expenses WHERE amount = ?", (77.77,))[0]
        assert row["description"] is None

    def test_missing_description_field_succeeds_with_null(self, auth):
        data = valid_form(amount="55.55")
        del data["description"]
        resp = auth.post(URL, data=data)
        assert resp.status_code == 302
        row = _rows("SELECT description FROM expenses WHERE amount = ?", (55.55,))[0]
        assert row["description"] is None

    def test_description_is_stripped(self, auth):
        auth.post(URL, data=valid_form(description="   Padded Note   "))
        rows = _rows("SELECT description FROM expenses WHERE description LIKE ?", ("%Padded Note%",))
        assert len(rows) == 1
        assert rows[0]["description"] == "Padded Note"

    def test_description_exactly_200_chars_accepted(self, auth):
        before = expense_count()
        resp = auth.post(URL, data=valid_form(description="a" * 200))
        assert resp.status_code == 302
        assert expense_count() == before + 1

    def test_description_201_chars_rejected(self, auth):
        assert_rejected(auth, valid_form(description="a" * 201), MSG_DESC)

    def test_description_with_only_padding_beyond_200_is_stripped_first(self, auth):
        before = expense_count()
        resp = auth.post(URL, data=valid_form(description="a" * 200 + "   "))
        assert resp.status_code == 302, "Whitespace is stripped before length check"
        assert expense_count() == before + 1


class TestRounding:
    @pytest.mark.parametrize(
        "raw, expected",
        [("10.126", 10.13), ("10.123", 10.12), ("5", 5.0), ("99.9", 99.9)],
    )
    def test_amount_rounded_to_two_decimals(self, auth, raw, expected):
        resp = auth.post(URL, data=valid_form(amount=raw, description="RoundXyz"))
        assert resp.status_code == 302
        row = _rows("SELECT amount FROM expenses WHERE description = ?", ("RoundXyz",))[0]
        assert row["amount"] == pytest.approx(expected, abs=1e-9)


class TestRequiredFields:
    @pytest.mark.parametrize("field", ["amount", "category", "date"])
    def test_empty_required_field_rejected(self, auth, field):
        assert_rejected(auth, valid_form(**{field: ""}), MSG_REQUIRED)

    @pytest.mark.parametrize("field", ["amount", "category", "date"])
    def test_missing_required_field_rejected(self, auth, field):
        data = valid_form()
        del data[field]
        assert_rejected(auth, data, MSG_REQUIRED)

    def test_all_empty_rejected(self, auth):
        assert_rejected(
            auth, {"amount": "", "category": "", "date": "", "description": ""}, MSG_REQUIRED
        )


class TestAmountValidation:
    @pytest.mark.parametrize(
        "amount",
        ["0", "0.00", "-5", "-0.01", "abc", "12abc", "1000000.01", "1000001", "9999999999"],
    )
    def test_invalid_amount_rejected(self, auth, amount):
        assert_rejected(auth, valid_form(amount=amount), MSG_AMOUNT)

    @pytest.mark.parametrize("amount", ["nan", "inf", "-inf"])
    def test_non_finite_amount_rejected(self, auth, amount):
        before = expense_count()
        resp = auth.post(URL, data=valid_form(amount=amount))
        assert resp.status_code == 200
        assert MSG_AMOUNT.encode() in resp.data
        assert expense_count() == before


class TestCategoryValidation:
    @pytest.mark.parametrize(
        "category", ["Groceries", "food", "FOOD", "Food ", "'; DROP TABLE expenses;--"]
    )
    def test_category_not_in_list_rejected(self, auth, category):
        assert_rejected(auth, valid_form(category=category), MSG_CATEGORY)


class TestDateValidation:
    def test_future_date_rejected(self, auth):
        future = (date.today() + timedelta(days=1)).isoformat()
        assert_rejected(auth, valid_form(date=future), MSG_DATE)

    def test_far_future_date_rejected(self, auth):
        assert_rejected(auth, valid_form(date="2999-01-01"), MSG_DATE)

    @pytest.mark.parametrize(
        "bad", ["not-a-date", "15/12/2020", "2020-13-01", "2020-02-30", "20200101", "2020-1-1x"]
    )
    def test_bad_format_or_invalid_date_rejected(self, auth, bad):
        assert_rejected(auth, valid_form(date=bad), MSG_DATE)


class TestValidationOrder:
    def test_required_checked_before_amount(self, auth):
        resp = assert_rejected(auth, valid_form(amount="-1", date=""), MSG_REQUIRED)
        assert MSG_AMOUNT.encode() not in resp.data

    def test_amount_checked_before_category(self, auth):
        resp = assert_rejected(auth, valid_form(amount="0", category="Nope"), MSG_AMOUNT)
        assert MSG_CATEGORY.encode() not in resp.data

    def test_category_checked_before_date(self, auth):
        resp = assert_rejected(auth, valid_form(category="Nope", date="2999-01-01"), MSG_CATEGORY)
        assert MSG_DATE.encode() not in resp.data

    def test_date_checked_before_description(self, auth):
        resp = assert_rejected(
            auth, valid_form(date="2999-01-01", description="a" * 201), MSG_DATE
        )
        assert MSG_DESC.encode() not in resp.data


class TestValuesPreservedOnError:
    def test_submitted_values_kept_after_error(self, auth):
        d = past_date(10)
        resp = auth.post(
            URL,
            data={
                "amount": "-3",
                "category": "Transport",
                "date": d,
                "description": "KeepMeXyz",
            },
        )
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert MSG_AMOUNT in html
        assert "-3" in html
        assert d in html, "Submitted date should be kept, not reset to today"
        assert "KeepMeXyz" in html
        assert "Transport" in html

    def test_error_message_hidden_html_escaped(self, auth):
        resp = auth.post(URL, data=valid_form(amount="abc", description="<script>x</script>"))
        assert b"<script>x</script>" not in resp.data, "User input must be escaped"


class TestUserIsolation:
    def test_second_user_does_not_see_first_users_expense(self, client, login, make_user):
        login()
        client.post(URL, data=valid_form(description="PrivateDemoOnlyXyz"))
        assert b"PrivateDemoOnlyXyz" in client.get("/profile").data
        client.get("/logout")

        make_user("Other Person", "other@example.com", "password123")
        resp = login("other@example.com", "password123")
        assert resp.status_code in (200, 302)
        profile = client.get("/profile")
        assert profile.status_code == 200
        assert b"PrivateDemoOnlyXyz" not in profile.data

    def test_second_users_expense_saved_under_their_id(self, client, login, make_user):
        uid = make_user("Other Person", "other@example.com", "password123")
        login("other@example.com", "password123")
        client.post(URL, data=valid_form(description="OtherUserRowXyz"))
        row = _rows("SELECT user_id FROM expenses WHERE description = ?", ("OtherUserRowXyz",))[0]
        assert row["user_id"] == uid
        assert row["user_id"] != user_id_for("demo@spendly.com")


class TestSqlInjection:
    def test_injection_in_description_stored_literally(self, auth):
        payload = "x'); DROP TABLE expenses;--"
        resp = auth.post(URL, data=valid_form(description=payload))
        assert resp.status_code == 302
        rows = _rows("SELECT description FROM expenses WHERE description = ?", (payload,))
        assert len(rows) == 1, "Payload should be stored as plain text"
        assert expense_count() > 0, "expenses table must still exist"


class TestOtherRoutesUnchanged:
    def test_edit_still_placeholder(self, auth):
        resp = auth.get("/expenses/1/edit")
        assert resp.status_code == 200
        assert resp.data.strip(), "Edit placeholder string should still be returned"
        assert b"<form" not in resp.data

    def test_delete_still_placeholder(self, auth):
        resp = auth.get("/expenses/1/delete")
        assert resp.status_code == 200
        assert resp.data.strip(), "Delete placeholder string should still be returned"
        assert b"<form" not in resp.data


class TestTemplateStyling:
    def test_no_hardcoded_hex_colours_in_template_or_css(self):
        import os
        import re

        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        paths = [
            os.path.join(root, "templates", "add_expense.html"),
            os.path.join(root, "static", "css", "add-expense.css"),
        ]
        hex_re = re.compile(r"#[0-9a-fA-F]{3,8}\b")
        for path in paths:
            if not os.path.exists(path):
                continue  # CSS file is optional per spec
            with open(path, encoding="utf-8") as fh:
                content = fh.read()
            # Ignore Jinja/HTML anchors such as href="#content" only when not valid hex colours.
            assert not hex_re.search(content), f"Hardcoded hex colour found in {path}"
