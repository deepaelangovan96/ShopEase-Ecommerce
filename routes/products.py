from flask import Blueprint, abort, render_template, request

from models import Category, Product

products_bp = Blueprint("products", __name__, url_prefix="/products")


@products_bp.route("/")
def listing():
    search = request.args.get("q", "").strip()[:100]
    category_slug = request.args.get("category", "").strip()
    query = Product.query.filter_by(is_active=True)
    if search:
        query = query.filter(
            Product.name.ilike(f"%{search}%")
            | Product.description.ilike(f"%{search}%")
        )
    if category_slug:
        query = query.join(Category).filter(Category.slug == category_slug)
    products = query.order_by(Product.created_at.desc()).all()
    categories = Category.query.order_by(Category.name).all()
    return render_template(
        "products.html",
        products=products,
        categories=categories,
        search=search,
        selected_category=category_slug,
    )


@products_bp.route("/<int:product_id>")
def detail(product_id):
    product = Product.query.filter_by(id=product_id, is_active=True).first()
    if not product:
        abort(404)
    return render_template("product_details.html", product=product)
