import os
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from storage import db, USING_SUPABASE

BASE_DIR = Path(__file__).resolve().parent

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-change-me")
app.config["UPLOAD_FOLDER"] = BASE_DIR / "static" / "uploads"
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024  # 4 MB (Vercel body limit ~4.5 MB)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
PROPERTY_TYPES = ["Apartment", "House", "Villa", "Studio", "Office", "Shop"]


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# --------------------------------------------------------------------------- #
# Helpers / auth
# --------------------------------------------------------------------------- #
def current_user():
    """Return the currently logged-in user dict, or None."""
    uid = db.resolve_session(session_user_id())
    if uid is None:
        return None
    return db.get_user(uid)


def session_user_id():
    token = g.get("_session")
    if token is None:
        token = g._session = request.cookies.get("session_token")
    return token


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session_user_id() is None:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        if user["role"] != "admin":
            flash("You do not have permission to access that page.", "error")
            return redirect(url_for("property_list"))
        return view(*args, **kwargs)

    return wrapped


def inject_user():
    g.current_user = current_user()


app.before_request(inject_user)

# --------------------------------------------------------------------------- #
# Demo data is intentionally NOT seeded here: this module is imported on every
# serverless cold start. Seed once by running `python -m storage.seed`.
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# Auth routes
# --------------------------------------------------------------------------- #
@app.route("/")
def home():
    return redirect(url_for("property_list"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = db.authenticate(email, password)
        if user:
            g._session = db.login(user["id"])
            resp = redirect(url_for("admin_dashboard" if user["role"] == "admin" else "property_list"))
            resp.set_cookie("session_token", g._session, httponly=True, samesite="Lax")
            flash(f"Welcome back, {user['name']}!", "success")
            return resp
        flash("Invalid email or password.", "error")
    return render_template("auth/login.html")


@app.route("/register", methods=["GET", "POST"])
@login_required
def register():
    # Registration is admin-only.
    if current_user()["role"] != "admin":
        abort(403)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "user")
        if not all([name, email, password]):
            flash("All fields are required.", "error")
        elif db.get_user_by_email(email):
            flash("A user with that email already exists.", "error")
        else:
            user = db.create_user(name=name, email=email, password=password, role=role)
            flash(f"Created account for {user['name']} ({user['role']}).", "success")
            return redirect(url_for("user_list"))
    return render_template("auth/register.html")


@app.route("/logout")
@login_required
def logout():
    db.logout(session_user_id())
    resp = redirect(url_for("login"))
    resp.delete_cookie("session_token")
    flash("You have been logged out.", "info")
    return resp


# --------------------------------------------------------------------------- #
# Property routes
# --------------------------------------------------------------------------- #
@app.route("/properties")
def property_list():
    properties = db.list_properties()
    query = request.args.get("q", "").strip().lower()
    ptype = request.args.get("type", "").strip()
    if query:
        properties = [
            p
            for p in properties
            if query in p["title"].lower()
            or query in p["location"].lower()
            or query in p["description"].lower()
        ]
    if ptype:
        properties = [p for p in properties if p["type"] == ptype]
    return render_template(
        "user/property_list.html",
        properties=properties,
        types=PROPERTY_TYPES,
        query=query,
        ptype=ptype,
    )


@app.route("/properties/<int:pid>")
def property_detail(pid):
    prop = db.get_property(pid)
    if prop is None:
        abort(404)
    return render_template("user/property_detail.html", prop=prop)


# --------------------------------------------------------------------------- #
# Rental request routes
# --------------------------------------------------------------------------- #
@app.route("/properties/<int:pid>/request", methods=["GET", "POST"])
@login_required
def rental_request(pid):
    prop = db.get_property(pid)
    if prop is None:
        abort(404)
    user = current_user()
    if request.method == "POST":
        name = request.form.get("full_name", user["name"])
        email = request.form.get("email", user["email"])
        phone = request.form.get("phone", "")
        message = request.form.get("message", "")
        move_in = request.form.get("move_in", "")
        if not all([name, email, phone]):
            flash("Name, email and phone are required.", "error")
        else:
            req = db.create_request(
                property_id=pid,
                user_id=user["id"],
                name=name,
                email=email,
                phone=phone,
                message=message,
                move_in=move_in,
            )
            flash("Your rental request has been submitted!", "success")
            return redirect(url_for("property_detail", pid=pid))
    return render_template(
        "user/rental_request.html", prop=prop, user=user
    )


# --------------------------------------------------------------------------- #
# Admin: property management
# --------------------------------------------------------------------------- #
@app.route("/admin")
@admin_required
def admin_dashboard():
    stats = {
        "properties": len(db.list_properties()),
        "requests": len(db.list_requests()),
        "pending": len([r for r in db.list_requests() if r["status"] == "pending"]),
        "users": len(db.list_users()),
    }
    recent = db.list_requests()[:5]
    return render_template("admin/dashboard.html", stats=stats, recent=recent)


@app.route("/admin/properties")
@admin_required
def admin_properties():
    return render_template(
        "admin/properties.html",
        properties=db.list_properties(),
        stat_count=len(db.list_properties()),
    )


@app.route("/admin/properties/new", methods=["GET", "POST"])
@admin_required
def add_property():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        ptype = request.form.get("type", "").strip()
        location = request.form.get("location", "").strip()
        price = request.form.get("price", "").strip()
        rooms = request.form.get("rooms", "1").strip()
        description = request.form.get("description", "").strip()
        image = request.files.get("image")

        errors = []
        if not all([title, ptype, location, price]):
            errors.append("Title, type, location and price are required.")
        if not price.replace(".", "", 1).isdigit():
            errors.append("Price must be a number.")
        if image and image.filename and not allowed_file(image.filename):
            errors.append("Image must be a PNG, JPG, JPEG, GIF or WEBP file.")

        if not errors:
            image_name = None
            if image and image.filename:
                try:
                    image_name = db.save_image(image)
                except Exception as exc:
                    flash(
                        "Could not upload the image. Is the storage bucket "
                        "configured? (See SUPABASE storage policies.)",
                        "error",
                    )
                    return redirect(url_for("add_property"))
            prop = db.create_property(
                title=title,
                ptype=ptype,
                location=location,
                price=float(price),
                rooms=int(rooms) if rooms.isdigit() else 0,
                description=description,
                image=image_name,
            )
            flash(f"Property '{prop['title']}' added!", "success")
            return redirect(url_for("admin_properties"))
        for e in errors:
            flash(e, "error")

    return render_template(
        "admin/add_property.html", types=PROPERTY_TYPES, selected={}
    )


@app.route("/admin/properties/<int:pid>/delete", methods=["POST"])
@admin_required
def delete_property(pid):
    prop = db.get_property(pid)
    if prop is None:
        abort(404)
    db.delete_property(pid)
    flash(f"Property '{prop['title']}' deleted.", "info")
    return redirect(url_for("admin_properties"))


@app.route("/admin/properties/<int:pid>/edit", methods=["GET", "POST"])
@admin_required
def edit_property(pid):
    prop = db.get_property(pid)
    if prop is None:
        abort(404)
    if request.method == "POST":
        title = request.form.get("title", prop["title"]).strip()
        ptype = request.form.get("type", prop["type"]).strip()
        location = request.form.get("location", prop["location"]).strip()
        price = request.form.get("price", str(prop["price"])).strip()
        rooms = request.form.get("rooms", str(prop["rooms"])).strip()
        description = request.form.get("description", prop["description"]).strip()
        if not all([title, ptype, location, price]):
            flash("Title, type, location and price are required.", "error")
        else:
            db.update_property(
                pid,
                title=title,
                ptype=ptype,
                location=location,
                price=float(price),
                rooms=int(rooms) if rooms.isdigit() else prop["rooms"],
                description=description,
            )
            flash("Property updated!", "success")
            return redirect(url_for("admin_properties"))
    return render_template(
        "admin/add_property.html", types=PROPERTY_TYPES, prop=prop, is_edit=True
    )


# --------------------------------------------------------------------------- #
# Admin: user & request management
# --------------------------------------------------------------------------- #
@app.route("/admin/users")
@admin_required
def user_list():
    return render_template("admin/users.html", users=db.list_users())


@app.route("/admin/users/<uid>/delete", methods=["POST"])
@admin_required
def delete_user(uid):
    # User ids are integers in local mode and UUIDs in Supabase mode.
    try:
        uid_parsed = int(uid)
    except ValueError:
        uid_parsed = uid
    if str(uid_parsed) == str(current_user()["id"]):
        flash("You cannot delete your own account.", "error")
        return redirect(url_for("user_list"))
    user = db.get_user(uid_parsed)
    if user is None:
        abort(404)
    db.delete_user(uid_parsed)
    flash(f"User '{user['email']}' deleted.", "info")
    return redirect(url_for("user_list"))


@app.route("/admin/requests")
@admin_required
def request_list():
    all_reqs = db.list_requests()
    status = request.args.get("status", "")
    if status in ("pending", "approved", "rejected"):
        all_reqs = [r for r in all_reqs if r["status"] == status]
    return render_template("admin/requests.html", requests=all_reqs, status=status)


@app.route("/admin/requests/<int:rid>/<status>", methods=["POST"])
@admin_required
def update_request(rid, status):
    if status not in ("pending", "approved", "rejected"):
        abort(400)
    db.update_request_status(rid, status)
    flash(f"Request marked as {status}.", "success")
    return redirect(url_for("request_list"))


@app.route("/admin/requests/<int:rid>/delete", methods=["POST"])
@admin_required
def delete_request(rid):
    db.delete_request(rid)
    flash("Request deleted.", "info")
    return redirect(url_for("request_list"))


# --------------------------------------------------------------------------- #
# Static image serving
# --------------------------------------------------------------------------- #
@app.route("/img/<filename>")
def uploaded_image(filename):
    if USING_SUPABASE:
        return redirect(db.image_url(filename))
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


# --------------------------------------------------------------------------- #
# App entry
# --------------------------------------------------------------------------- #
@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
