"""Shared test fixtures.

The database is redirected to a temp directory *before* `app` is imported, so
the real `expense_tracker.db` is never read or written by the test suite.
"""
import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import database.db as db  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="spendly-tests-")
db.DB_PATH = os.path.join(_TEST_DIR, "test.db")

from app import app as flask_app  # noqa: E402  (import runs init_db and seed_db on the temp DB)

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"


@pytest.fixture
def fresh_db():
    """Reset the temp database to the schema plus the demo user and seeded expenses."""
    if os.path.exists(db.DB_PATH):
        os.remove(db.DB_PATH)
    db.init_db()
    db.seed_db()
    return db.DB_PATH


@pytest.fixture
def client(fresh_db, tmp_path):
    """Test client with an isolated database and an isolated avatar directory."""
    flask_app.config["TESTING"] = True
    flask_app.config["AVATAR_DIR"] = str(tmp_path / "avatars")
    with flask_app.test_client() as test_client:
        yield test_client


@pytest.fixture
def login(client):
    """Return a function that logs the test client in and returns the response."""

    def _login(email=DEMO_EMAIL, password=DEMO_PASSWORD):
        return client.post("/login", data={"email": email, "password": password})

    return _login


@pytest.fixture
def make_user():
    """Return a function that creates a user and returns its id."""

    def _make_user(name, email, password="password123"):
        return db.create_user(name, email, password)

    return _make_user
