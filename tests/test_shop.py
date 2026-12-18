import base64
from io import BytesIO
import tempfile
import unittest
from decimal import Decimal

from app import create_app
from extensions import db
from models import CartItem, Order, OrderItem, Product, User


class ShopEaseTestCase(unittest.TestCase):
    def setUp(self):
        self.upload_dir = tempfile.TemporaryDirectory()
        self.app = create_app(
            {
                "TESTING": True,
                "WTF_CSRF_ENABLED": False,
                "SQLALCHEMY_DATABASE_URI": "sqlite://",
                "UPLOAD_FOLDER": self.upload_dir.name,
                "SECRET_KEY": "test-key",
            }
        )
        self.context = self.app.app_context()
        self.context.push()
        db.drop_all()
        db.create_all()
        self.client = self.app.test_client()
        self.customer = self.make_user("customer@example.com")
        self.admin = self.make_user("admin@example.com", role="admin")
        self.product = Product(
            name="Everyday Tote",
            description="A sturdy canvas tote for daily use.",
            price=Decimal("24.50"),
            stock=5,
            is_active=True,
        )
        db.session.add(self.product)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.upload_dir.cleanup()

    @staticmethod
    def make_user(email, role="user"):
        user = User(name="Test Shopper", email=email, phone="5550100100", role=role)
        user.set_password("secure-test-password")
        db.session.add(user)
        db.session.commit()
        return user

    def login(self, email="customer@example.com"):
        return self.client.post(
            "/login",
            data={"email": email, "password": "secure-test-password"},
            follow_redirects=True,
        )

    def test_registration_login_and_password_hash(self):
        response = self.client.post(
            "/register",
            data={
                "name": "New Shopper",
                "email": "new@example.com",
                "phone": "5550100101",
                "password": "new-secure-password",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        user = User.query.filter_by(email="new@example.com").one()
        self.assertNotEqual(user.password_hash, "new-secure-password")
        self.assertTrue(user.check_password("new-secure-password"))
        self.assertEqual(self.login("new@example.com").status_code, 200)

    def test_admin_routes_require_admin_role(self):
        self.login()
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.client.post("/logout")
        self.login("admin@example.com")
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_admin_login_rejects_customers_and_accepts_admins(self):
        response = self.client.get("/admin/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"flask --app app create-admin", response.data)
        response = self.client.post(
            "/admin/login",
            data={"email": "customer@example.com", "password": "secure-test-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Administrator email or password is incorrect.", response.data)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        response = self.client.post(
            "/admin/login",
            data={"email": "admin@example.com", "password": "secure-test-password"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"YOUR STORE AT A GLANCE", response.data)

    def test_create_admin_cli_command(self):
        runner = self.app.test_cli_runner()
        args = [
            "create-admin",
            "--name",
            "CLI Administrator",
            "--email",
            "cli-admin@example.com",
            "--phone",
            "5550100102",
        ]
        result = runner.invoke(
            args=args, input="SecureAdminPass123!\nSecureAdminPass123!\n"
        )
        self.assertEqual(result.exit_code, 0, result.output)
        admin = User.query.filter_by(email="cli-admin@example.com").one()
        self.assertTrue(admin.is_admin)
        self.assertTrue(admin.check_password("SecureAdminPass123!"))
        user_id = admin.id
        result = runner.invoke(
            args=args, input="ChangedAdminPass123!\nChangedAdminPass123!\n"
        )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(User.query.filter_by(email="cli-admin@example.com").count(), 1)
        admin = db.session.get(User, user_id)
        self.assertTrue(admin.check_password("ChangedAdminPass123!"))

    def test_create_admin_promotes_existing_account_without_replacing_identity(self):
        runner = self.app.test_cli_runner()
        result = runner.invoke(
            args=[
                "create-admin",
                "--name",
                "Replacement Name",
                "--email",
                self.customer.email,
                "--phone",
                "5550100199",
            ],
            input="SecureAdminPass123!\nSecureAdminPass123!\n",
        )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(User.query.filter_by(email=self.customer.email).count(), 1)
        account = db.session.get(User, self.customer.id)
        self.assertEqual(account.name, "Test Shopper")
        self.assertEqual(account.phone, "5550100100")
        self.assertTrue(account.is_admin)
        self.assertTrue(account.check_password("SecureAdminPass123!"))

    def test_existing_login_redirects_admin_to_dashboard(self):
        response = self.client.post(
            "/login",
            data={"email": "admin@example.com", "password": "secure-test-password"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/admin/")

    def test_customer_and_admin_pages_render(self):
        self.login()
        self.client.post(f"/cart/add/{self.product.id}", data={"quantity": "1"})
        for path in (
            "/",
            "/products/",
            f"/products/{self.product.id}",
            "/cart/",
            "/my-orders",
            "/track",
            "/checkout",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
        self.client.post("/logout")
        self.login("admin@example.com")
        for path in (
            "/admin/",
            "/admin/products",
            f"/admin/products/{self.product.id}/edit",
            "/admin/orders",
            "/admin/customers",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)

    def test_admin_product_create_edit_delete_and_search(self):
        self.login("admin@example.com")
        response = self.client.post(
            "/admin/products",
            data={
                "name": "Desk Lamp",
                "description": "A warm reading light for your desk.",
                "price": "39.95",
                "stock": "8",
                "category": "Home",
                "is_active": "on",
                "image": (BytesIO(base64.b64decode(
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
                    "lXcAAAAASUVORK5CYII="
                )), "desk-lamp.png"),
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        product = Product.query.filter_by(name="Desk Lamp").one()
        self.assertTrue(product.image_url.startswith("/static/uploads/"))
        response = self.client.get("/")
        self.assertIn(b"Desk Lamp", response.data)
        response = self.client.get("/admin/products?q=Desk+Lamp")
        self.assertIn(b"Desk Lamp", response.data)
        response = self.client.get("/admin/products?q=not-a-product")
        self.assertIn(b"No products match", response.data)
        response = self.client.get(f"/products/?q=Desk+Lamp")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Desk Lamp", response.data)
        self.client.post(
            f"/admin/products/{product.id}/edit",
            data={
                "name": "Desk Lamp Plus",
                "description": "An updated warm reading light.",
                "price": "45.00",
                "stock": "9",
                "category": "Home",
                "is_active": "on",
            },
        )
        self.assertEqual(db.session.get(Product, product.id).name, "Desk Lamp Plus")
        self.client.post(f"/admin/products/{product.id}/delete")
        self.assertIsNone(db.session.get(Product, product.id))

    def test_cart_limits_checkout_stock_and_repeat_submission(self):
        self.login()
        response = self.client.post(
            f"/cart/add/{self.product.id}", data={"quantity": "3"}, follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CartItem.query.one().quantity, 3)
        response = self.client.post(
            f"/cart/add/{self.product.id}", data={"quantity": "3"}, follow_redirects=True
        )
        self.assertIn(b"Only 5", response.data)
        response = self.client.post(
            "/checkout",
            data={
                "customer_name": "Test Shopper",
                "customer_email": "customer@example.com",
                "customer_phone": "5550100100",
                "shipping_address": "10 Market Street, Springfield, 12345",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.query.count(), 1)
        self.assertEqual(db.session.get(Product, self.product.id).stock, 2)
        self.assertEqual(CartItem.query.count(), 0)
        order = Order.query.one()
        self.assertEqual(order.total, Decimal("73.50"))
        self.assertEqual(order.items[0].product_name, "Everyday Tote")
        self.client.post("/checkout", data={})
        self.assertEqual(Order.query.count(), 1)

    def test_checkout_rejects_quantity_above_remaining_inventory(self):
        self.login()
        self.client.post(
            f"/cart/add/{self.product.id}", data={"quantity": "5"}
        )
        self.product.stock = 2
        db.session.commit()
        response = self.client.post(
            "/checkout",
            data={
                "customer_name": "Test Shopper",
                "customer_email": "customer@example.com",
                "customer_phone": "5550100100",
                "shipping_address": "10 Market Street, Springfield, 12345",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.query.count(), 0)
        self.assertEqual(db.session.get(Product, self.product.id).stock, 2)

    def test_order_ownership_public_tracking_and_api(self):
        order = Order(
            user_id=self.customer.id,
            customer_name="Test Shopper",
            customer_email="customer@example.com",
            customer_phone="5550100100",
            shipping_address="Private delivery address, Springfield",
            total=Decimal("24.50"),
        )
        order.items.append(
            __import__("models").OrderItem(
                product_name="Everyday Tote", unit_price=Decimal("24.50"), quantity=1
            )
        )
        db.session.add(order)
        db.session.commit()
        self.assertEqual(self.client.get(f"/order/{order.order_number}").status_code, 302)
        response = self.client.post("/track", data={"order_number": order.order_number})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Sign in to your ShopEase account", response.data)
        self.assertNotIn(b"Private delivery address", response.data)
        response = self.client.get("/api/v1/products")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Everyday Tote", response.data)
        self.assertEqual(self.client.get("/api/v1/orders").status_code, 401)
        self.login()
        self.assertEqual(self.client.get(f"/order/{order.order_number}").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/orders").status_code, 200)

    def test_cancelling_order_restocks_once(self):
        order = Order(
            user_id=self.customer.id,
            customer_name="Test Shopper",
            customer_email="customer@example.com",
            customer_phone="5550100100",
            shipping_address="10 Market Street, Springfield, 12345",
            total=Decimal("24.50"),
            status="Pending",
        )
        order.items.append(
            OrderItem(
                product_id=self.product.id,
                product_name=self.product.name,
                unit_price=self.product.price,
                quantity=2,
            )
        )
        self.product.stock = 3
        db.session.add(order)
        db.session.commit()
        self.login("admin@example.com")
        self.client.post(f"/admin/orders/{order.id}/status", data={"status": "Cancelled"})
        self.assertEqual(db.session.get(Product, self.product.id).stock, 5)
        self.client.post(f"/admin/orders/{order.id}/status", data={"status": "Cancelled"})
        self.assertEqual(db.session.get(Product, self.product.id).stock, 5)


if __name__ == "__main__":
    unittest.main()
