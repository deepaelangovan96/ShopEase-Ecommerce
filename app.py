from pathlib import Path

import click
from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import LoginManager, current_user

from config import Config
from extensions import csrf, db
from models import Category, Order, Product, User

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    upload_folder = Path(app.config["UPLOAD_FOLDER"])
    if not upload_folder.is_absolute():
        upload_folder = Path(app.root_path) / upload_folder
    app.config["UPLOAD_FOLDER"] = str(upload_folder)
    upload_folder.mkdir(parents=True, exist_ok=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from routes.admin import admin_bp
    from routes.api import api_bp
    from routes.auth import auth_bp
    from routes.cart import cart_bp
    from routes.orders import orders_bp
    from routes.products import products_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)

    @app.context_processor
    def inject_shared_template_values():
        from utils import cart_count

        from datetime import datetime

        return {"cart_item_count": cart_count(current_user), "current_year": datetime.now().year}

    @app.route("/")
    def home():
        featured = (
            Product.query.filter_by(is_active=True)
            .order_by(Product.created_at.desc())
            .limit(8)
            .all()
        )
        categories = Category.query.order_by(Category.name).all()
        return render_template("index.html", products=featured, categories=categories)

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def upload_too_large(_error):
        flash("That image is too large. Please choose a file under 4 MB.", "danger")
        return redirect(url_for("admin.products"))

    @app.cli.command("init-db")
    def init_db_command():
        """Create the tables and the initial empty database."""
        db.create_all()
        click.echo("Database tables are ready.")

    @app.cli.command("create-admin")
    @click.option("--name", prompt="Administrator name")
    @click.option("--email", prompt="Administrator email")
    @click.option("--phone", prompt="Phone number")
    @click.password_option()
    def create_admin_command(name, email, phone, password):
        """Create an administrator, or promote an existing account with that email."""
        email = email.strip().lower()
        if not email or "@" not in email:
            raise click.ClickException("Enter a valid administrator email address.")
        if not name.strip() or len(name.strip()) > 120:
            raise click.ClickException("Enter an administrator name of at most 120 characters.")
        if len(phone.strip()) < 7 or len(phone.strip()) > 30:
            raise click.ClickException("Enter a valid phone number.")
        if len(password) < 10 or len(password) > 128:
            raise click.ClickException(
                "Use an administrator password between 10 and 128 characters."
            )

        matches = User.query.filter(db.func.lower(User.email) == email).all()
        if len(matches) > 1:
            raise click.ClickException(
                "Multiple accounts use that email with different capitalization; "
                "resolve those records before creating an administrator."
            )
        user = matches[0] if matches else User(
            name=name.strip(), email=email, phone=phone.strip()
        )
        user.role = "admin"
        user.set_password(password)
        if not matches:
            db.session.add(user)
        db.session.commit()
        action = "updated existing account" if matches else "created account"
        click.echo(f"Administrator {action} for {email}.")

    with app.app_context():
        db.create_all()

    return app


app = create_app()
