import re
from urllib.parse import urljoin, urlparse

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user

from extensions import db
from models import User

auth_bp = Blueprint("auth", __name__)


def is_safe_redirect(target):
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in {"http", "https"} and ref_url.netloc == test_url.netloc


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        errors = []
        if not name or len(name) > 120:
            errors.append("Enter your name (up to 120 characters).")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            errors.append("Enter a valid email address.")
        if (
            len(phone) > 30
            or len(re.sub(r"\D", "", phone)) < 7
            or re.search(r"^[0-9+().\-\s]+$", phone) is None
        ):
            errors.append("Enter a valid phone number.")
        if len(password) < 8 or len(password) > 128:
            errors.append("Your password must be between 8 and 128 characters.")
        if User.query.filter_by(email=email).first():
            errors.append("An account with that email already exists.")
        if errors:
            for error in errors:
                flash(error, "danger")
            return render_template("register.html")
        user = User(name=name, email=email, phone=phone, role="user")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash("Your account is ready. Please sign in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("Email or password is incorrect.", "danger")
            return render_template("login.html")
        login_user(user, remember=False, fresh=True)
        flash(f"Welcome back, {user.name.split()[0]}!", "success")
        target = request.args.get("next")
        if is_safe_redirect(target):
            return redirect(target)
        return redirect(url_for("admin.dashboard" if user.is_admin else "home"))
    return render_template("login.html")


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin.dashboard"))
        abort(403)
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email, role="admin").first()
        if not user or not user.check_password(password):
            flash("Administrator email or password is incorrect.", "danger")
            return render_template("admin_login.html")
        login_user(user, remember=False, fresh=True)
        flash(f"Welcome back, {user.name.split()[0]}!", "success")
        target = request.args.get("next")
        if is_safe_redirect(target) and urlparse(target).path.startswith("/admin/"):
            return redirect(target)
        return redirect(url_for("admin.dashboard"))
    return render_template("admin_login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("home"))
