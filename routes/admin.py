from decimal import Decimal, InvalidOperation
from pathlib import Path
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from sqlalchemy import func, update

from extensions import db
from models import CartItem, Order, OrderItem, Product, User
from utils import admin_required, get_or_create_category, save_product_image

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
ORDER_STATUSES = ("Pending", "Confirmed", "Shipped", "Delivered", "Cancelled")


def product_values(form):
    name = form.get("name", "").strip()
    description = form.get("description", "").strip()
    category_name = form.get("category", "").strip()
    raw_price = form.get("price", "").strip()
    raw_stock = form.get("stock", "").strip()
    if len(raw_price) > 12 or len(raw_stock) > 10:
        raise ValueError("Enter a valid price and whole-number stock quantity.")
    try:
        price = Decimal(raw_price)
        stock = int(raw_stock)
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a valid price and whole-number stock quantity.")
    if not name or len(name) > 160:
        raise ValueError("Product name is required and must be under 160 characters.")
    if not description or len(description) > 10000:
        raise ValueError("Add a product description (up to 10,000 characters).")
    if not price.is_finite() or price < 0 or price > Decimal("99999999.99"):
        raise ValueError("Price must be a positive amount below 100,000,000.")
    if stock < 0 or stock > 2147483647:
        raise ValueError("Stock must be zero or more.")
    if len(category_name) > 80:
        raise ValueError("Category names must be 80 characters or fewer.")
    return name, description, price.quantize(Decimal("0.01")), stock, category_name


def apply_product_form(product):
    name, description, price, stock, category_name = product_values(request.form)
    product.name = name
    product.description = description
    product.price = price
    product.stock = stock
    product.category = get_or_create_category(category_name)
    product.is_active = request.form.get("is_active") == "on"
    image = request.files.get("image")
    if image and image.filename:
        product.image_url = save_product_image(image)


@admin_bp.get("/")
@admin_required
def dashboard():
    stats = {
        "users": User.query.filter_by(role="user").count(),
        "products": Product.query.count(),
        "orders": Order.query.count(),
        "revenue": (
            db.session.query(func.coalesce(func.sum(Order.total), 0))
            .filter(Order.status == "Delivered")
            .scalar()
        ),
    }
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(8).all()
    return render_template("admin/dashboard.html", stats=stats, orders=recent_orders)


@admin_bp.route("/products", methods=["GET", "POST"])
@admin_required
def products():
    if request.method == "POST":
        try:
            product = Product()
            apply_product_form(product)
            db.session.add(product)
            db.session.commit()
            flash("Product created.", "success")
            return redirect(url_for("admin.products"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
    search = request.args.get("q", "").strip()[:100]
    query = Product.query
    if search:
        query = query.filter(
            Product.name.ilike(f"%{search}%")
            | Product.description.ilike(f"%{search}%")
        )
    items = query.order_by(Product.created_at.desc()).all()
    return render_template("admin/products.html", products=items, search=search)


@admin_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(product_id):
    product = db.session.get(Product, product_id) or abort(404)
    if request.method == "POST":
        try:
            apply_product_form(product)
            db.session.commit()
            flash("Product updated.", "success")
            return redirect(url_for("admin.products"))
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "danger")
    return render_template("admin/product_form.html", product=product, title="Edit product")


@admin_bp.post("/products/<int:product_id>/delete")
@admin_required
def delete_product(product_id):
    product = db.session.get(Product, product_id) or abort(404)
    CartItem.query.filter_by(product_id=product.id).delete()
    OrderItem.query.filter_by(product_id=product.id).update({OrderItem.product_id: None})
    image_url = product.image_url
    db.session.delete(product)
    db.session.commit()
    if image_url and image_url.startswith("/static/uploads/"):
        filename = image_url.rsplit("/", 1)[-1]
        image_path = Path(current_app.config["UPLOAD_FOLDER"]) / filename
        if image_path.is_file():
            image_path.unlink()
    flash("Product deleted.", "info")
    return redirect(url_for("admin.products"))


@admin_bp.get("/orders")
@admin_required
def orders():
    items = Order.query.order_by(Order.created_at.desc()).all()
    return render_template(
        "admin/orders.html", orders=items, statuses=ORDER_STATUSES
    )


@admin_bp.post("/orders/<int:order_id>/status")
@admin_required
def update_order_status(order_id):
    order = db.session.get(Order, order_id) or abort(404)
    status = request.form.get("status", "")
    if status not in ORDER_STATUSES:
        flash("Choose a valid order status.", "danger")
        return redirect(url_for("admin.orders"))
    if order.status == "Cancelled" and status != "Cancelled":
        flash("Cancelled orders cannot be reopened.", "warning")
        return redirect(url_for("admin.orders"))
    if order.status == status:
        flash("Order status is already up to date.", "info")
        return redirect(url_for("admin.orders"))
    changed = db.session.execute(
        update(Order)
        .where(Order.id == order.id, Order.status == order.status)
        .values(status=status)
    )
    if changed.rowcount != 1:
        db.session.rollback()
        flash("This order was updated by someone else. Refresh and try again.", "warning")
        return redirect(url_for("admin.orders"))
    if status == "Cancelled":
        for item in order.items:
            if item.product_id:
                Product.query.filter_by(id=item.product_id).update(
                    {Product.stock: Product.stock + item.quantity}
                )
    db.session.commit()
    flash("Order status updated.", "success")
    return redirect(url_for("admin.orders"))


@admin_bp.get("/customers")
@admin_required
def customers():
    users = User.query.filter_by(role="user").order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=users)
