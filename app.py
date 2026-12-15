import os
import secrets
import sqlite3
from datetime import datetime

from flask import (
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from database import queries
from database.db import (
    CATEGORIES,
    create_expense,
    create_user,
    get_db,
    get_profile_picture,
    get_user_by_email,
    init_db,
    seed_db,
    set_profile_picture,
)
from database.queries import (
    format_inr,
    get_category_breakdown,
    get_date_range,
    get_recent_expenses,
    get_summary_stats,
    get_user_profile,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")
app.jinja_env.filters["inr"] = format_inr

# Form posts may carry a picture of up to 2 MB, plus multipart overhead.
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 + 64 * 1024
# Read by the picture routes at request time, so tests can point it elsewhere.
app.config["AVATAR_DIR"] = os.path.join(app.static_folder, "uploads", "avatars")

# Expense form limits. The template reads these too, so the HTML and the
# server-side messages cannot drift from the checks.
EXPENSE_AMOUNT_MIN = 0.01
EXPENSE_AMOUNT_MAX = 1_000_000
EXPENSE_DESCRIPTION_MAX = 200

with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    def show_error(message):
        return render_template(
            "register.html", error=message, name=name, email=email
        )

    if not name or not email or not password or not confirm_password:
        return show_error("All fields are required.")

    local, _, domain = email.partition("@")
    if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
        return show_error("Please enter a valid email address.")

    if len(password) < 8:
        return show_error("Password must be at least 8 characters.")

    if password != confirm_password:
        return show_error("Passwords do not match.")

    duplicate_message = "An account with this email already exists."
    if get_user_by_email(email) is not None:
        return show_error(duplicate_message)

    try:
        create_user(name, email, password)
    except sqlite3.IntegrityError:
        return show_error(duplicate_message)

    return redirect(url_for("login", registered=1))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if session.get("user_id"):
            return redirect(url_for("profile"))
        registered = request.args.get("registered") == "1"
        return render_template("login.html", registered=registered)

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    def show_error(message):
        return render_template("login.html", error=message, email=email)

    if not email or not password:
        return show_error("All fields are required.")

    user = get_user_by_email(email)
    if user is None or not check_password_hash(user["password_hash"], password):
        return show_error("Invalid email or password.")

    session.clear()
    session["user_id"] = user["id"]
    return redirect(url_for("profile"))


@app.route("/analytics")
def analytics():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    return render_template("analytics.html")


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


# ===== SECTION 1: PROFILE PICTURE (subagent 1) =====
MAX_PICTURE_BYTES = 2 * 1024 * 1024
PICTURE_TYPE_ERROR = "Please choose a PNG, JPG or WebP image."
PICTURE_SIZE_ERROR = "Picture must be 2 MB or smaller."
PICTURE_EXTENSIONS = {".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".webp": "webp"}


def _detect_image_type(head_bytes):
    """Return "png", "jpg" or "webp" from the leading bytes, or None if unknown."""
    if head_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head_bytes.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head_bytes[:4] == b"RIFF" and head_bytes[8:12] == b"WEBP":
        return "webp"
    return None


def _remove_picture_file(user_id, filename):
    """Delete a stored picture file, best-effort. Only this user's bare file names are touched."""
    if not filename or os.path.basename(filename) != filename:
        return
    if not filename.startswith(f"{user_id}_"):
        return
    try:
        os.remove(os.path.join(app.config["AVATAR_DIR"], filename))
    except OSError:
        pass


def _picture_error_page(user_id, message, status):
    """Re-render /profile with a picture form error, or send a missing user to login."""
    context = _profile_context(user_id, request.args, error=message)
    if context is None:
        session.clear()
        return redirect(url_for("login"))
    return render_template("profile.html", **context), status


@app.route("/profile/picture", methods=["GET"])
def profile_picture():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    filename = get_profile_picture(user_id)
    if not filename:
        abort(404)

    response = send_from_directory(
        app.config["AVATAR_DIR"], filename, conditional=True
    )
    response.headers["Cache-Control"] = "private, no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/profile/picture", methods=["POST"])
def upload_profile_picture():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    file = request.files.get("picture")
    if file is None or not file.filename:
        return _picture_error_page(user_id, PICTURE_TYPE_ERROR, 400)

    data = file.read(MAX_PICTURE_BYTES + 1)
    if len(data) > MAX_PICTURE_BYTES:
        return _picture_error_page(user_id, PICTURE_SIZE_ERROR, 400)

    # The client's file name is only used to read the extension; the bytes
    # decide the type, and the stored name is generated here.
    ext = os.path.splitext(file.filename)[1].lower()
    expected = PICTURE_EXTENSIONS.get(ext)
    if expected is None or _detect_image_type(data[:12]) != expected:
        return _picture_error_page(user_id, PICTURE_TYPE_ERROR, 400)

    avatar_dir = app.config["AVATAR_DIR"]
    os.makedirs(avatar_dir, exist_ok=True)
    filename = f"{user_id}_{secrets.token_hex(8)}.{expected}"
    path = os.path.join(avatar_dir, filename)
    old_filename = get_profile_picture(user_id)

    with open(path, "wb") as handle:
        handle.write(data)
    try:
        set_profile_picture(user_id, filename)
    except Exception:
        try:
            os.remove(path)
        except OSError:
            pass
        raise

    if old_filename != filename:
        _remove_picture_file(user_id, old_filename)
    return redirect(url_for("profile"))


@app.route("/profile/picture/delete", methods=["POST"])
def delete_profile_picture():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    old_filename = get_profile_picture(user_id)
    set_profile_picture(user_id, None)
    _remove_picture_file(user_id, old_filename)
    return redirect(url_for("profile"))


@app.errorhandler(413)
def request_too_large(error):
    # MAX_CONTENT_LENGTH makes Flask raise 413 before the view runs.
    user_id = session.get("user_id")
    if user_id:
        context = _profile_context(user_id, request.args, error=PICTURE_SIZE_ERROR)
        if context is not None:
            return render_template("profile.html", **context), 413
    return "Request entity too large.", 413
# ===== END SECTION 1 =====


# ===== SECTION 2: FILTERS AND API (subagent 2) =====
def _profile_context(user_id, args, error=None):
    """Build the template context for /profile, or return None if the user is gone."""
    user = get_user_profile(user_id)
    if user is None:
        return None

    filters = queries.build_expense_filters(args)
    date_from = filters["date_from"]
    date_to = filters["date_to"]
    category = filters["category"]

    # The menu lists only categories with spend in the period, so it is built
    # without the category filter. The selected category is always kept.
    period_categories = get_category_breakdown(user_id, date_from, date_to)
    category_options = [cat["name"] for cat in period_categories]
    if category and category not in category_options:
        category_options.append(category)

    if category is None:
        categories = period_categories
    else:
        categories = get_category_breakdown(user_id, date_from, date_to, category)

    hour = datetime.now().hour
    if hour < 12:
        greeting = "Good morning"
    elif hour < 17:
        greeting = "Good afternoon"
    else:
        greeting = "Good evening"

    return {
        "user": user,
        "greeting": greeting,
        "range_key": filters["range_key"],
        "filters": filters,
        "category_options": category_options,
        "sort_options": queries.SORT_LABELS,
        "error": error,
        "stats": get_summary_stats(user_id, date_from, date_to, category),
        "categories": categories,
        "expenses": get_recent_expenses(
            user_id, date_from, date_to, category=category,
            sort_key=filters["sort_key"],
        ),
    }


@app.route("/profile")
def profile():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    context = _profile_context(user_id, request.args)
    if context is None:
        session.clear()
        return redirect(url_for("login"))

    return render_template("profile.html", **context)


@app.route("/api/expenses")
def api_expenses():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Not logged in."}), 401

    filters = queries.build_expense_filters(request.args)
    rows = queries.get_filtered_expenses(user_id, filters, limit=500)
    totals = queries.get_filtered_total(user_id, filters)

    response = jsonify({
        "expenses": [
            {
                "id": row["id"],
                "date": row["date"],
                "description": row["description"],
                "category": row["category"],
                "amount": float(row["amount"]),
            }
            for row in rows
        ],
        "count": totals["count"],
        "total": totals["total"],
    })
    response.headers["Cache-Control"] = "no-store"
    return response
# ===== END SECTION 2 =====


def _validate_expense_form(form):
    """Check the add-expense form. Return (values, error); error is None when valid.

    Checks run in order and stop at the first failure. `values` holds the
    submitted strings so the form can be re-filled after an error. Category
    is not stripped: it must match the allowlist exactly.
    """
    values = {
        "amount": form.get("amount", "").strip(),
        "category": form.get("category", ""),
        "date": form.get("date", "").strip(),
        "description": form.get("description", "").strip(),
    }

    if not values["amount"] or not values["category"].strip() or not values["date"]:
        return values, "All fields except description are required."

    # Round before the range check, so a value such as 0.004 that would be
    # stored as 0.00 is rejected. nan fails the range check, because every
    # comparison with nan is False.
    try:
        amount = round(float(values["amount"]), 2)
    except ValueError:
        amount = None
    if amount is None or not (EXPENSE_AMOUNT_MIN <= amount <= EXPENSE_AMOUNT_MAX):
        return values, (
            f"Amount must be a number between {EXPENSE_AMOUNT_MIN:.2f} "
            f"and {EXPENSE_AMOUNT_MAX:,}."
        )

    if values["category"] not in CATEGORIES:
        return values, "Please choose a valid category."

    # strptime accepts forms like 2024-1-5, so also require the round trip to
    # match the input exactly.
    try:
        parsed_date = datetime.strptime(values["date"], "%Y-%m-%d")
    except ValueError:
        return values, "Date must be a valid date that is not in the future."
    if (
        parsed_date.strftime("%Y-%m-%d") != values["date"]
        or parsed_date.date() > datetime.now().date()
    ):
        return values, "Date must be a valid date that is not in the future."

    if len(values["description"]) > EXPENSE_DESCRIPTION_MAX:
        return values, (
            f"Description must be {EXPENSE_DESCRIPTION_MAX} characters or fewer."
        )

    return values, None


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    today = datetime.now().strftime("%Y-%m-%d")

    def render_form(values, error=None):
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            today=today,
            values=values,
            error=error,
            amount_max=EXPENSE_AMOUNT_MAX,
            description_max=EXPENSE_DESCRIPTION_MAX,
        )

    if request.method == "GET":
        return render_form(
            {"amount": "", "category": "", "date": today, "description": ""}
        )

    values, error = _validate_expense_form(request.form)
    if error:
        return render_form(values, error)

    create_expense(
        user_id,
        round(float(values["amount"]), 2),
        values["category"],
        values["date"],
        values["description"] or None,
    )
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
