from functools import wraps

from flask import Blueprint, jsonify, request
from flask_login import current_user

from models import Order, Product

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")


def api_login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return jsonify({"error": "Authentication required"}), 401
        return view(*args, **kwargs)

    return wrapped


def product_json(product):
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "price": str(product.price),
        "stock": product.stock,
        "image_url": product.image_url,
        "category": product.category.name if product.category else None,
    }


@api_bp.get("/products")
def products():
    query = Product.query.filter_by(is_active=True)
    search = request.args.get("q", "").strip()[:100]
    if search:
        query = query.filter(Product.name.ilike(f"%{search}%"))
    results = query.order_by(Product.id.desc()).limit(100).all()
    return jsonify({"items": [product_json(product) for product in results]})


@api_bp.get("/products/<int:product_id>")
def product_detail(product_id):
    product = Product.query.filter_by(id=product_id, is_active=True).first()
    if not product:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(product_json(product))


def order_json(order):
    return {
        "order_id": order.order_number,
        "status": order.status,
        "total": str(order.total),
        "payment_method": order.payment_method,
        "shipping_address": order.shipping_address,
        "created_at": order.created_at.isoformat(),
        "items": [
            {
                "product": item.product_name,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
            }
            for item in order.items
        ],
    }


@api_bp.get("/orders")
@api_login_required
def orders():
    query = Order.query.order_by(Order.created_at.desc())
    if not current_user.is_admin:
        query = query.filter_by(user_id=current_user.id)
    return jsonify({"items": [order_json(order) for order in query.limit(100).all()]})


@api_bp.get("/orders/<order_number>")
@api_login_required
def order_detail(order_number):
    query = Order.query.filter_by(order_number=order_number)
    if not current_user.is_admin:
        query = query.filter_by(user_id=current_user.id)
    order = query.first()
    if not order:
        return jsonify({"error": "Order not found"}), 404
    return jsonify(order_json(order))
