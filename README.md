# LINKIN STORE

A small online shop for new musical instruments. Web Development capstone (UDE5007CM).
Built with Python/Flask, PostgreSQL, HTML, CSS and plain JavaScript. Money is simulated.

## Features
- Catalogue with search and filters (category, brand, price)
- Product pages with stock; reviews only from buyers whose order was delivered
- Register, log in, log out
- Cart saved in the database
- Demo bank cards: payment moves pretend money to the shop; cancelling refunds it
- Delivery tracking: waiting, accepted, on the way (staff), delivered (the customer confirms receipt)
- Staff can upload product photos
- Checkout, order history, edit delivery details, cancel an order
- Form checks in the browser (JavaScript) and again on the server
- Staff area: add, edit, delete products; update and delete orders
- JSON REST API

## Run it on Windows with PyCharm

**You need:** Python 3.13 (python.org, tick "Add python.exe to PATH"), PostgreSQL, PyCharm, Git.

1. **Open the project.** Unzip it, then in PyCharm choose *File > Open* and pick the `linkin-store` folder.
2. **Create a virtual environment** (a private box of packages for this project only).
   *Settings > Project > Python Interpreter > Add Interpreter > Local > Virtualenv*, location `.venv`.
3. **Open a new terminal** (bottom of PyCharm). The line should start with `(.venv)`.
4. **Install packages:** `python -m pip install -r requirements.txt`
5. **Check PostgreSQL is running.** You do not need to create any database: the app does it.
6. **Create your settings file:** `copy .env.example .env`, then open `.env` and fill in:
   - your PostgreSQL password in both database lines
     (if it contains `@ : / # %`, those must be percent-encoded, e.g. `@` becomes `%40`)
   - a secret key: run `python -c "import secrets; print(secrets.token_hex(32))"`
   - the two starter account passwords (8+ characters)
7. **Start the shop:** `flask --app app run --debug` and open http://127.0.0.1:5000
   On the first start it creates the database, tables and demo data by itself.
   (`--debug` shows errors and reloads on changes. Never use it on the live site.)

| Account | Email | Password |
|---|---|---|
| Staff | admin@linkin.example | your `SEED_ADMIN_PASSWORD` |
| Customer | demo@linkin.example | your `SEED_DEMO_PASSWORD` |

Every customer gets the demo card `0000 1111 2222 3333` with 30 000 000 so'm. Never enter a real card.

**Staff panel:** log out, then log in with the staff account. It opens automatically.
Changing a password in `.env` later has no effect until you reset.

**Starting products.** A fresh database is filled from `seed_catalog/catalog.json` and the photos in `seed_catalog/photos/`.
After you change products in the staff panel, run `flask --app app export-catalog` to save today's products and photos
as the new starting data (users and orders are not exported). Then commit the `seed_catalog` folder.

To start over: `flask --app app init-db --reset` (this erases all data).
You must do this once if your database was made by an earlier version.

## Documentation
- [API documentation](docs/API.md)
- [User guide](docs/USER_GUIDE.md)
- [Database and ER diagram](docs/DATABASE.md)
- [Middleware explained](docs/MIDDLEWARE.md)
- [Security](docs/SECURITY.md)

## Tests
`pytest` runs the automated tests on `TEST_DATABASE_URL`. That database is **erased** each time.

## API

| Method and address | Who | Does |
|---|---|---|
| GET /api/categories | anyone | list categories |
| GET /api/products?q=&category=&brand=&min_price=&max_price= | anyone | search |
| GET /api/products/ID | anyone | one product |
| POST /api/products, PUT or DELETE /api/products/ID | staff | create, replace, delete |
| GET /api/products/ID/reviews | anyone | list reviews |
| POST /api/products/ID/reviews | logged in | add a review |
| GET /api/cart | logged in | see cart |
| POST, PATCH, DELETE /api/cart/PRODUCT_ID | logged in | add, set quantity, remove |
| GET /api/wallet | logged in | card balance and payments |
| GET, POST /api/orders | logged in | list, pay and create from cart (needs `card_number`) |
| GET /api/orders/ID | owner or staff | one order |
| PATCH /api/orders/ID | owner (cancel only) or staff | next status or cancel |
| DELETE /api/orders/ID | staff | delete a cancelled order |
| GET /api/csrf-token, POST /api/login | anyone | for API testing |
| GET /health | anyone | is the site and database up? |

**Testing with Postman:** (1) `GET /api/csrf-token`. (2) `POST /api/login` with header
`X-CSRFToken` and JSON `{"email": "...", "password": "..."}`. (3) Use the **new** token from
the login reply for later changes. On the HTTPS live site also add a `Referer` header set to
your site address.

## Deploy on Render (free)

1. Push this project to GitHub (check `.env` is **not** listed).
2. On render.com: *New > Postgres*, free plan. Copy its **Internal Database URL**.
3. *New > Web Service*, connect the repository, same region as the database.
   - Build command: `pip install -r requirements.txt && flask --app app init-db`
   - Start command: `gunicorn app:app`
   - Health check path: `/health`
4. Add environment variables: `SECRET_KEY` (a new one), `DATABASE_URL`, `SEED_ADMIN_PASSWORD`,
   `SEED_DEMO_PASSWORD`, `PRODUCTION=1`, `PYTHON_VERSION=3.13.5`.
5. Deploy, then open the address and `/health`.

**Free plan limits** ([Render docs](https://render.com/docs/free), checked December 2026):
the site sleeps after 15 minutes without visitors and takes about a minute to wake;
the free database expires 30 days after creation. Open the site a few minutes before a demo.

## Known limitations
- Money is simulated; no email or password reset
- Login throttle (5 tries, 15 minutes) is kept in memory and resets on restart
- Logging out clears the browser's cookie, but a previously copied cookie works until it expires
- No database migrations: changing a table design means resetting the database
- Photos are stored in the database: simple, but not suited to thousands of large images
