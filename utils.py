import re
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import abort, current_app, flash, redirect, request, session, url_for
from flask_login import current_user
from werkzeug.utils import secure_filename

from extensions import db
from models import Category

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.full_path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please sign in with an administrator account.", "warning")
            return redirect(url_for("auth.admin_login", next=request.full_path))
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def slugify(value):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", value.lower())).strip("-")


def get_or_create_category(name):
    name = name.strip()
    if not name:
        return None
    category = Category.query.filter(db.func.lower(Category.name) == name.lower()).first()
    if category:
        return category
    base_slug = slugify(name)
    if not base_slug:
        raise ValueError("Enter a category name containing letters or numbers.")
    slug = base_slug
    suffix = 2
    while Category.query.filter_by(slug=slug).first():
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    category = Category(name=name, slug=slug)
    db.session.add(category)
    return category


def save_product_image(file_storage):
    if not file_storage or not file_storage.filename:
        return None
    filename = secure_filename(file_storage.filename)
    if "." not in filename or filename.rsplit(".", 1)[1].lower() not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValueError("Choose a PNG, JPG, JPEG, WEBP, or GIF image.")
    extension = filename.rsplit(".", 1)[1].lower()
    signature = file_storage.stream.read(12)
    file_storage.stream.seek(0)
    valid_signatures = {
        "png": signature.startswith(b"\x89PNG\r\n\x1a\n"),
        "jpg": signature.startswith(b"\xff\xd8\xff"),
        "jpeg": signature.startswith(b"\xff\xd8\xff"),
        "webp": signature.startswith(b"RIFF") and signature[8:12] == b"WEBP",
        "gif": signature.startswith((b"GIF87a", b"GIF89a")),
    }
    if not valid_signatures[extension]:
        raise ValueError("The uploaded file does not match its image format.")
    new_name = f"{uuid4().hex}.{extension}"
    folder = Path(current_app.config["UPLOAD_FOLDER"])
    folder.mkdir(parents=True, exist_ok=True)
    file_storage.save(folder / new_name)
    return f"/static/uploads/{new_name}"


def cart_count(user):
    if not user or not user.is_authenticated:
        return 0
    return sum(item.quantity for item in user.cart_items)


def get_or_create_checkout_key():
    key = session.get("checkout_key")
    if not key:
        key = uuid4().hex
        session["checkout_key"] = key
    return key
