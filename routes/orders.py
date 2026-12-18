from decimal import Decimal
import re
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import CartItem, Order, OrderItem, Product, cart_subtotal
from utils import get_or_create_checkout_key, login_required

orders_bp = Blueprint("orders", __name__)
ORDER_STATUSES = ("Pending", "Confirmed", "Shipped", "Delivered", "Cancelled")


@orders_bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items = CartItem.query.filter_by(user_id=current_user.id).all()
    if not items:
        flash("Your cart is empty.", "info")
        return redirect(url_for("products.listing"))
    key = get_or_create_checkout_key()
    if request.method == "POST":
        name = request.form.get("customer_name", "").strip()
        email = request.form.get("customer_email", "").strip().lower()
        phone = request.form.get("customer_phone", "").strip()
        address = request.form.get("shipping_address", "").strip()
        valid_email = re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        valid_phone = (
            len(phone) <= 30
            and len(re.sub(r"\D", "", phone)) >= 7
            and re.fullmatch(r"[0-9+().\-\s]+", phone) is not None
        )
        if (
            not name or len(name) > 120 or not valid_email or len(email) > 255
            or not valid_phone or len(address) < 10 or len(address) > 1000
        ):
            flash("Please enter valid contact details and a complete shipping address.", "danger")
            return render_template(
                "checkout.html", items=items, subtotal=cart_subtotal(items)
            )

        existing = Order.query.filter_by(idempotency_key=key).first()
        if existing:
            session.pop("checkout_key", None)
            return redirect(url_for("orders.confirmation", order_number=existing.order_number))

        try:
            total = Decimal("0.00")
            order = Order(
                idempotency_key=key,
                user_id=current_user.id,
                customer_name=name,
                customer_email=email,
                customer_phone=phone,
                shipping_address=address,
                total=Decimal("0.00"),
                payment_method="Cash on Delivery",
                status="Pending",
            )
            db.session.add(order)
            db.session.flush()
            for item in items:
                product = item.product
                if not product or not product.is_active:
                    raise ValueError("A product in your cart is no longer available.")
                changed = db.session.execute(
                    update(Product)
                    .where(Product.id == product.id, Product.stock >= item.quantity)
                    .values(stock=Product.stock - item.quantity)
                )
                if changed.rowcount != 1:
                    raise ValueError(f"Not enough stock remains for {product.name}.")
                line_total = Decimal(product.price) * item.quantity
                total += line_total
                db.session.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        product_name=product.name,
                        unit_price=Decimal(product.price),
                        quantity=item.quantity,
                    )
                )
            order.total = total
            CartItem.query.filter_by(user_id=current_user.id).delete()
            db.session.commit()
        except ValueError as error:
            db.session.rollback()
            flash(str(error), "warning")
            return redirect(url_for("cart.view_cart"))
        except IntegrityError:
            db.session.rollback()
            duplicate = Order.query.filter_by(idempotency_key=key).first()
            if duplicate:
                session.pop("checkout_key", None)
                return redirect(url_for("orders.confirmation", order_number=duplicate.order_number))
            raise

        session.pop("checkout_key", None)
        flash("Your order has been placed successfully.", "success")
        return redirect(url_for("orders.confirmation", order_number=order.order_number))
    return render_template("checkout.html", items=items, subtotal=cart_subtotal(items))


@orders_bp.route("/order-confirmation/<order_number>")
@login_required
def confirmation(order_number):
    order = Order.query.filter_by(
        order_number=order_number, user_id=current_user.id
    ).first_or_404()
    return render_template("order_confirmation.html", order=order)


@orders_bp.route("/my-orders")
@login_required
def my_orders():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template("my_orders.html", orders=orders)


@orders_bp.route("/track", methods=["GET", "POST"])
def track():
    order = None
    can_view_private_details = False
    searched = request.method == "POST" or bool(request.args.get("order_number"))
    if searched:
        order_number = request.values.get("order_number", "").strip().upper()
        order = Order.query.filter_by(order_number=order_number).first()
        if not order:
            flash("We couldn't find an order with that ID.", "warning")
        else:
            can_view_private_details = (
                current_user.is_authenticated
                and (current_user.is_admin or current_user.id == order.user_id)
            )
    return render_template(
        "track_order.html",
        order=order,
        searched=searched,
        can_view_private_details=can_view_private_details,
    )


@orders_bp.route("/order/<order_number>")
@login_required
def detail(order_number):
    query = Order.query.filter_by(order_number=order_number)
    if not current_user.is_admin:
        query = query.filter_by(user_id=current_user.id)
    order = query.first_or_404()
    return render_template("order_detail.html", order=order)
