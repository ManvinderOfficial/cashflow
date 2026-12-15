import os
import sqlite3
from datetime import date

from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "expense_tracker.db",
)

CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
]


def get_db():
    """Return a SQLite connection with row_factory and foreign keys enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables if they do not already exist. Safe to call repeatedly."""
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT    NOT NULL,
            email         TEXT    NOT NULL UNIQUE,
            password_hash TEXT    NOT NULL,
            created_at    TEXT    DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS expenses (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id),
            amount      REAL    NOT NULL,
            category    TEXT    NOT NULL,
            date        TEXT    NOT NULL,
            description TEXT,
            created_at  TEXT    DEFAULT (datetime('now'))
        );
        """
    )

    # CREATE TABLE IF NOT EXISTS does not add columns to a table that already
    # exists, so add the Step 5 column only when it is missing.
    user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "profile_picture" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN profile_picture TEXT")

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_expenses_user_date "
        "ON expenses (user_id, date)"
    )
    conn.commit()
    conn.close()


def seed_db():
    """Insert demo data once. Returns early if the users table already has rows."""
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count > 0:
        conn.close()
        return

    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Demo User", "demo@spendly.com", generate_password_hash("demo123")),
    )
    user_id = cursor.lastrowid

    # Dates fall on days 1-28 of the current month so they are valid in any month.
    month = date.today().strftime("%Y-%m")
    sample_expenses = [
        (2450.50, "Food", 1, "Weekly groceries and vegetables"),
        (1180.00, "Food", 3, "Dinner out with friends"),
        (620.00, "Transport", 5, "Metro card recharge"),
        (899.00, "Bills", 8, "Mobile and broadband bill"),
        (480.00, "Health", 12, "Pharmacy"),
        (1299.00, "Entertainment", 15, "Streaming subscription"),
        (1875.25, "Shopping", 20, "Clothes and footwear"),
        (350.00, "Other", 25, "Gift for a friend"),
    ]
    conn.executemany(
        "INSERT INTO expenses (user_id, amount, category, date, description) "
        "VALUES (?, ?, ?, ?, ?)",
        [
            (user_id, amount, category, f"{month}-{day:02d}", description)
            for amount, category, day, description in sample_expenses
        ],
    )
    conn.commit()
    conn.close()


def get_user_by_email(email):
    """Return the user row with this email, or None if no such user exists."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
    finally:
        conn.close()


def create_user(name, email, password):
    """Insert a new user with a hashed password and return the new user id.

    Raises sqlite3.IntegrityError if the email is already registered.
    """
    conn = get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, generate_password_hash(password)),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def create_expense(user_id, amount, category, expense_date, description):
    """Insert an expense for a user and return the new expense id.

    `description` may be None. `expense_date` is a YYYY-MM-DD string.
    """
    conn = get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, expense_date, description),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def set_profile_picture(user_id, filename):
    """Store the picture file name for a user. Pass None to clear it."""
    conn = get_db()
    try:
        conn.execute(
            "UPDATE users SET profile_picture = ? WHERE id = ?",
            (filename, user_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_profile_picture(user_id):
    """Return the stored picture file name for a user, or None."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT profile_picture FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()
    return row["profile_picture"] if row else None


if __name__ == "__main__":
    init_db()
    seed_db()
    print(f"Database ready at {DB_PATH}")
