# ShopEase — Online Shopping Platform

ShopEase is a responsive Flask storefront backed by SQLAlchemy. Customers can register, browse and search a live catalogue, manage a database-backed cart, check out with Cash on Delivery, and follow their orders. Administrators have protected product, customer, order, and store-statistics pages. No sample products are inserted; add real items through the admin catalogue.

## Features

- Flask sessions, Flask-Login, Werkzeug password hashes, role-protected admin pages, and CSRF protection for forms.
- Six SQLAlchemy tables: `users`, `categories`, `products`, `cart_items`, `orders`, and `order_items`.
- Persistent cart, server-side quantity/stock validation, atomic stock deduction, immutable order-item price/name snapshots, and repeat-submit protection.
- Admin product creation, editing, image uploads, visibility, deletion, order-status updates, customer listing, and delivered-order revenue.
- Responsive Bootstrap storefront and JSON endpoints for products and the signed-in user's orders.
- SQLite is the local default; set `DATABASE_URL` to use MySQL.

## Requirements

- Python 3.10 or newer
- MySQL Server 8+ (optional when using the local SQLite default)

## Run locally on Windows

Open PowerShell in the project directory:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set a private Flask secret in `.env` before using the app beyond local development. For example, generate one with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Set `SECRET_KEY` in `.env` to the generated value. The default database is SQLite and is created automatically at `instance/shopease.db`; no products are preloaded. Then create an administrator (or promote an existing account with the same email, without creating a duplicate):

```powershell
flask --app app create-admin --name "ShopEase Admin" --email admin@shopease.local --phone 5550100100
```

Enter a password of at least 10 characters when prompted. For disposable local testing, you may use `ShopEaseAdmin123!`; change it before any shared or deployed use. The email and password are not embedded as an application default.

Start the development server:

```powershell
flask --app app run --debug
```

Visit <http://127.0.0.1:5000>. Sign in using the administrator email and password entered during `create-admin`. Use the Dashboard → Products page to add actual catalogue items.

The **Admin** link in the site navigation opens the administrator sign-in page. The first administrator must be created from the project terminal with `flask --app app create-admin`; public customer registration never grants an administrator role.

## MySQL setup

Create a database and a dedicated application user in MySQL, for example:

```sql
CREATE DATABASE shopease CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'shopease_app'@'localhost' IDENTIFIED BY 'use-a-unique-password';
GRANT ALL PRIVILEGES ON shopease.* TO 'shopease_app'@'localhost';
```

In `.env`, use:

```dotenv
DATABASE_URL=mysql+pymysql://shopease_app:URL_ENCODED_PASSWORD@localhost/shopease?charset=utf8mb4
```

URL-encode special characters in the database password. Start MySQL before starting Flask. SQLAlchemy creates the tables when the application starts; the optional explicit initialization command is `flask --app app init-db`. Keep `.env` private and set a strong, unique `SECRET_KEY` in every non-development environment.

## Tests

Run the focused automated application tests:

```powershell
python -m unittest discover -s tests -v
```

The test suite uses a temporary in-memory SQLite database and exercises account registration/login, admin authorization, product management and search, cart stock limits, checkout and stock deduction, order privacy/tracking, the JSON API, and cancellation restocking.

Manual smoke test:

1. Register a customer, sign out, then sign in again.
2. Create an admin with the CLI command above; verify `/admin` is inaccessible to a regular customer.
3. Add a product with stock in Admin → Products. Search for it in the storefront and open its detail page.
4. Add it to the cart, update quantity, and attempt a quantity greater than stock.
5. Place a COD order and verify that the cart empties and inventory falls by the ordered quantity.
6. Open My orders and use the order ID on Track an order. As a signed-out visitor, the tracker does not reveal the shipping address.
7. As admin, update the order status and verify inventory is restored once if you cancel it.
8. Check `GET /api/v1/products`; sign in and check `GET /api/v1/orders`.

## JSON endpoints

- `GET /api/v1/products?q=...` — browse/search active products (up to 100).
- `GET /api/v1/products/<product_id>` — one active product.
- `GET /api/v1/orders` — signed-in user's orders; admins see all.
- `GET /api/v1/orders/<order_number>` — one order, restricted to its owner or an admin.

The browser pages are the supported checkout and order-creation flow. Order writes are deliberately not exposed through an unauthenticated API.

## GitHub

From the project directory, create an empty GitHub repository, then:

```powershell
git init
git add .
git commit -m "Build ShopEase e-commerce application"
git branch -M main
git remote add origin https://github.com/YOUR-USER/YOUR-REPOSITORY.git
git push -u origin main
```

`.env`, uploaded images, the local SQLite database, and Python virtual environments are excluded by `.gitignore`. Review `git status` before pushing and never commit real credentials or customer data.
