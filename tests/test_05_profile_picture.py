"""Step 5 profile picture: upload, view, replace, remove and access rules."""
import io
import os
import sqlite3

import pytest

import database.db as db
from app import MAX_PICTURE_BYTES, _detect_image_type, app as flask_app

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f"
    b"\x00\x01\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP_BYTES = b"RIFF" + b"\x24\x00\x00\x00" + b"WEBP" + b"VP8 " + b"\x00" * 16
TEXT_BYTES = b"this is definitely not an image"

FORM_TYPE_ERROR = "Please choose a PNG, JPG or WebP image."
FORM_SIZE_ERROR = "Picture must be 2 MB or smaller."


def _avatar_dir():
    return flask_app.config["AVATAR_DIR"]


def _avatar_files():
    if not os.path.isdir(_avatar_dir()):
        return []
    return sorted(os.listdir(_avatar_dir()))


def _demo_id():
    return db.get_user_by_email(DEMO_EMAIL)["id"]


def _upload(client, name, data, content_type="image/png"):
    return client.post(
        "/profile/picture",
        data={"picture": (io.BytesIO(data), name, content_type)},
        content_type="multipart/form-data",
    )


# ------------------------------------------------------------------ #
# Helper                                                              #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "head, expected",
    [
        (PNG_BYTES[:12], "png"),
        (JPEG_BYTES[:12], "jpg"),
        (WEBP_BYTES[:12], "webp"),
        (TEXT_BYTES[:12], None),
        (b"RIFF\x00\x00\x00\x00WAVE", None),
        (b"", None),
    ],
)
def test_detect_image_type(head, expected):
    assert _detect_image_type(head) == expected


# ------------------------------------------------------------------ #
# Upload                                                              #
# ------------------------------------------------------------------ #

def test_valid_png_upload_stores_file_and_shows_picture(client, login):
    login()
    response = _upload(client, "me.png", PNG_BYTES)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")

    files = _avatar_files()
    assert len(files) == 1
    assert files[0].startswith(f"{_demo_id()}_")
    assert files[0].endswith(".png")
    assert "me" not in files[0]

    page = client.get("/profile").get_data(as_text=True)
    assert 'class="avatar-img"' in page
    assert "/profile/picture" in page
    assert 'action="/profile/picture"' in page


def test_extension_is_case_insensitive_and_jpeg_is_stored_as_jpg(client, login):
    login()
    response = _upload(client, "PHOTO.JPEG", JPEG_BYTES, "image/jpeg")

    assert response.status_code == 302
    files = _avatar_files()
    assert len(files) == 1
    assert files[0].endswith(".jpg")


def test_webp_upload_is_accepted(client, login):
    login()
    response = _upload(client, "pic.webp", WEBP_BYTES, "image/webp")

    assert response.status_code == 302
    assert _avatar_files()[0].endswith(".webp")


def test_replacing_picture_deletes_old_file(client, login):
    login()
    _upload(client, "first.png", PNG_BYTES)
    first = db.get_profile_picture(_demo_id())
    assert os.path.exists(os.path.join(_avatar_dir(), first))

    _upload(client, "second.jpg", JPEG_BYTES, "image/jpeg")
    second = db.get_profile_picture(_demo_id())

    assert second != first
    assert not os.path.exists(os.path.join(_avatar_dir(), first))
    assert os.path.exists(os.path.join(_avatar_dir(), second))
    assert len(_avatar_files()) == 1


def test_oversize_upload_returns_413_with_error_and_writes_nothing(client, login):
    login()
    too_big = PNG_BYTES + b"\x00" * (3 * 1024 * 1024)
    response = _upload(client, "big.png", too_big)

    assert response.status_code == 413
    assert FORM_SIZE_ERROR in response.get_data(as_text=True)
    assert _avatar_files() == []
    assert db.get_profile_picture(_demo_id()) is None


def test_just_over_two_megabytes_returns_400_with_size_error(client, login):
    login()
    data = PNG_BYTES + b"\x00" * (MAX_PICTURE_BYTES + 1 - len(PNG_BYTES))
    response = _upload(client, "edge.png", data)

    assert response.status_code == 400
    assert FORM_SIZE_ERROR in response.get_data(as_text=True)
    assert _avatar_files() == []


def test_oversize_upload_logged_out_redirects_to_login(client):
    # The login check runs before the body is read, so no 413 is raised.
    too_big = PNG_BYTES + b"\x00" * (3 * 1024 * 1024)
    response = _upload(client, "big.png", too_big)

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    assert _avatar_files() == []


def test_txt_upload_is_rejected_with_form_error(client, login):
    login()
    response = _upload(client, "notes.txt", TEXT_BYTES, "text/plain")

    assert response.status_code == 400
    assert FORM_TYPE_ERROR in response.get_data(as_text=True)
    assert _avatar_files() == []
    assert db.get_profile_picture(_demo_id()) is None


def test_text_file_renamed_to_png_is_rejected(client, login):
    login()
    response = _upload(client, "fake.png", TEXT_BYTES)

    assert response.status_code == 400
    assert FORM_TYPE_ERROR in response.get_data(as_text=True)
    assert _avatar_files() == []


def test_png_extension_with_jpeg_bytes_is_rejected(client, login):
    login()
    response = _upload(client, "mismatch.png", JPEG_BYTES, "image/png")

    assert response.status_code == 400
    assert FORM_TYPE_ERROR in response.get_data(as_text=True)
    assert _avatar_files() == []


def test_missing_file_field_is_rejected(client, login):
    login()
    response = client.post(
        "/profile/picture",
        data={"picture": (io.BytesIO(b""), "")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert FORM_TYPE_ERROR in response.get_data(as_text=True)


# ------------------------------------------------------------------ #
# Remove                                                              #
# ------------------------------------------------------------------ #

def test_delete_clears_column_and_removes_file(client, login):
    login()
    _upload(client, "me.png", PNG_BYTES)
    stored = db.get_profile_picture(_demo_id())
    assert stored is not None

    response = client.post("/profile/picture/delete")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")
    assert db.get_profile_picture(_demo_id()) is None
    assert not os.path.exists(os.path.join(_avatar_dir(), stored))

    page = client.get("/profile").get_data(as_text=True)
    assert 'class="avatar-img"' not in page
    assert 'action="/profile/picture/delete"' not in page


# ------------------------------------------------------------------ #
# View                                                                #
# ------------------------------------------------------------------ #

def test_get_picture_is_404_without_picture(client, login):
    login()
    response = client.get("/profile/picture")

    assert response.status_code == 404


def test_get_picture_returns_image_bytes_with_headers(client, login):
    login()
    _upload(client, "me.png", PNG_BYTES)

    response = client.get("/profile/picture")

    assert response.status_code == 200
    assert response.data == PNG_BYTES
    assert response.headers["Cache-Control"] == "private, no-cache"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_get_picture_logged_out_redirects_to_login(client):
    response = client.get("/profile/picture")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_logged_out_upload_and_delete_redirect_to_login(client):
    upload = _upload(client, "me.png", PNG_BYTES)
    delete = client.post("/profile/picture/delete")

    assert upload.status_code == 302
    assert "/login" in upload.headers["Location"]
    assert delete.status_code == 302
    assert "/login" in delete.headers["Location"]
    assert _avatar_files() == []


def test_other_user_cannot_see_first_users_picture(client, login, make_user):
    login()
    _upload(client, "demo.png", PNG_BYTES)
    assert client.get("/profile/picture").data == PNG_BYTES

    make_user("Bob", "bob@example.com", "bobpass123")
    client.get("/logout")
    login(email="bob@example.com", password="bobpass123")

    response = client.get("/profile/picture")
    assert response.status_code == 404

    _upload(client, "bob.jpg", JPEG_BYTES, "image/jpeg")
    response = client.get("/profile/picture")
    assert response.status_code == 200
    assert response.data == JPEG_BYTES
    assert response.data != PNG_BYTES


# ------------------------------------------------------------------ #
# Migration                                                           #
# ------------------------------------------------------------------ #

def test_init_db_adds_column_to_old_schema_and_keeps_rows(tmp_path):
    old_path = str(tmp_path / "old.db")
    conn = sqlite3.connect(old_path)
    conn.executescript(
        """
        CREATE TABLE users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT    NOT NULL,
            email         TEXT    NOT NULL UNIQUE,
            password_hash TEXT    NOT NULL,
            created_at    TEXT    DEFAULT (datetime('now'))
        );
        INSERT INTO users (name, email, password_hash)
            VALUES ('Old User', 'old@example.com', 'hash');
        """
    )
    conn.commit()
    conn.close()

    original_path = db.DB_PATH
    try:
        db.DB_PATH = old_path
        db.init_db()
        db.init_db()

        conn = sqlite3.connect(old_path)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        rows = conn.execute("SELECT name, email FROM users").fetchall()
        indexes = {row[1] for row in conn.execute("PRAGMA index_list(expenses)")}
        conn.close()

        assert "profile_picture" in columns
        assert rows == [("Old User", "old@example.com")]
        assert "idx_expenses_user_date" in indexes
    finally:
        db.DB_PATH = original_path
