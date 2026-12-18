from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import CartItem, Product, cart_subtotal
from utils import login_required

cart_bp = Blueprint("cart", __name__, url_prefix="/cart")


@cart_bp.route("/")
@login_required
def view_cart():
    items = CartItem.query.filter_by(user_id=current_user.id).all()
    return render_template("cart.html", items=items, subtotal=cart_subtotal(items))


@cart_bp.route("/add/<int:product_id>", methods=["POST"])
@login_required
def add(product_id):
    product = db.session.get(Product, product_id)
    if not product or not product.is_active:
        flash("That product is no longer available.", "danger")
        return redirect(url_for("products.listing"))
    try:
        quantity = int(request.form.get("quantity", "1"))
    except (TypeError, ValueError):
        quantity = 0
    if quantity < 1:
        flash("Choose a quantity of at least one.", "danger")
        return redirect(request.referrer or url_for("products.detail", product_id=product.id))
    item = CartItem.query.filter_by(user_id=current_user.id, product_id=product.id).first()
    requested = quantity + (item.quantity if item else 0)
    if requested > product.stock:
        flash(f"Only {product.stock} of this item are currently in stock.", "warning")
        return redirect(request.referrer or url_for("products.detail", product_id=product.id))
    if item:
        item.quantity = requested
    else:
        db.session.add(CartItem(user_id=current_user.id, product_id=product.id, quantity=quantity))
    db.session.commit()
    flash(f"{product.name} was added to your cart.", "success")
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/update/<int:item_id>", methods=["POST"])
@login_required
def update(item_id):
    item = CartItem.query.filter_by(id=item_id, user_id=current_user.id).first_or_404()
    try:
        quantity = int(request.form.get("quantity", "0"))
    except (TypeError, ValueError):
        quantity = 0
    if quantity < 1:
        flash("Quantity must be at least one.", "danger")
    elif not item.product or quantity > item.product.stock:
        flash("The requested quantity is not available in stock.", "warning")
    else:
        item.quantity = quantity
        db.session.commit()
        flash("Cart updated.", "success")
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/remove/<int:item_id>", methods=["POST"])
@login_required
def remove(item_id):
    item = CartItem.query.filter_by(id=item_id, user_id=current_user.id).first_or_404()
    db.session.delete(item)
    db.session.commit()
    flash("Item removed from your cart.", "info")
    return redirect(url_for("cart.view_cart"))
