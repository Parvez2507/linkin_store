"""Creates the database and tables, and fills them with demo data.

This happens by itself when the site starts. You can also run it by hand:

    flask --app app init-db          create tables, add data only if empty
    flask --app app init-db --reset  ERASE everything first
"""
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import click
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from .extensions import db
from .models import Brand, Card, Category, Product, User
from .services import create_card, make_photo, set_photo

CATALOG_FOLDER = Path(__file__).resolve().parent.parent / "seed_catalog"
CATALOG_FILE = CATALOG_FOLDER / "catalog.json"  # the shop's starting products, as plain text
PHOTO_FOLDER = CATALOG_FOLDER / "photos"        # their photos


def add_user(name, email, password_variable, is_admin):
    """Passwords come from .env, so none are written in the code."""
    password = os.environ.get(password_variable, "")
    if len(password) < 8:
        raise click.ClickException(f"Set {password_variable} (8+ characters) in .env")
    user = User(name=name, email=email, is_admin=is_admin)
    user.set_password(password)
    create_card(user)
    db.session.add(user)


def read_catalog():
    return json.loads(CATALOG_FILE.read_text(encoding="utf-8"))


def seed_products():
    """Fill an empty database from seed_catalog/catalog.json."""
    catalog = read_catalog()
    categories = {c["slug"]: Category(name=c["name"], slug=c["slug"]) for c in catalog["categories"]}
    brands = {name: Brand(name=name) for name in catalog["brands"]}
    db.session.add_all([*categories.values(), *brands.values()])
    for item in catalog["products"]:
        product = Product(name=item["name"], description=item["description"],
                          price=item["price"], stock=item["stock"], image=item["drawing"],
                          category=categories[item["category"]], brand=brands[item["brand"]])
        if item.get("photo"):  # Path(...).name keeps us inside the photos folder
            with open(PHOTO_FOLDER / Path(item["photo"]).name, "rb") as handle:
                set_photo(product, make_photo(SimpleNamespace(stream=handle)))
        db.session.add(product)
    db.session.commit()


def seed_accounts():
    """The staff account and one demo customer. Their passwords come from .env."""
    add_user("Shop Admin", "admin@linkin.example", "SEED_ADMIN_PASSWORD", True)
    add_user("Demo Customer", "demo@linkin.example", "SEED_DEMO_PASSWORD", False)
    db.session.commit()


def seed_data():
    """Everything a new shop starts with."""
    seed_products()
    seed_accounts()


def export_catalog():
    """Save the products now in the database (with their photos) into seed_catalog/.
    Returns how many products and photos were written."""
    PHOTO_FOLDER.mkdir(parents=True, exist_ok=True)
    for old in PHOTO_FOLDER.glob("*.jpg"):  # remove photos of products that no longer exist
        old.unlink()
    products = db.session.scalars(select(Product).order_by(Product.id)).all()
    entries, photos = [], 0
    for product in products:
        photo_name = None
        if product.photo:
            slug = re.sub(r"[^a-z0-9]+", "-", product.name.lower()).strip("-") or "product"
            photo_name = f"{product.id:02d}-{slug}.jpg"
            (PHOTO_FOLDER / photo_name).write_bytes(product.photo.data)
            photos += 1
        entries.append({"name": product.name, "category": product.category.slug,
                        "brand": product.brand.name, "price": product.price,
                        "stock": product.stock, "description": product.description,
                        "drawing": product.image, "photo": photo_name})
    catalog = {
        "categories": [{"name": c.name, "slug": c.slug}
                       for c in db.session.scalars(select(Category).order_by(Category.id))],
        "brands": [b.name for b in db.session.scalars(select(Brand).order_by(Brand.id))],
        "products": entries,
    }
    CATALOG_FILE.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
    return len(entries), photos


def can_connect(url):
    """True if we can open the database at this address."""
    engine = create_engine(url)
    try:
        with engine.connect():
            return True
    except OperationalError:
        return False
    finally:
        engine.dispose()


def ensure_database_exists(url):
    """Create the PostgreSQL database named in the address, if it is not there yet."""
    if can_connect(url):
        return  # normal case, including the live site

    url = make_url(url)
    # Every PostgreSQL server has a built-in database called "postgres".
    # We connect to it in order to create ours.
    # AUTOCOMMIT is needed: CREATE DATABASE cannot run inside a transaction.
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with server.connect() as connection:
            found = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database})
            if not found:
                # A database name cannot be a query parameter, so it is safely quoted
                name = server.dialect.identifier_preparer.quote(url.database)
                connection.execute(text(f"CREATE DATABASE {name}"))
                click.echo(f"Created database {url.database}.")
    finally:
        server.dispose()


def prepare_database(app):
    """Make sure the database, tables and starter data exist. Safe to run many times."""
    ensure_database_exists(app.config["SQLALCHEMY_DATABASE_URI"])
    with app.app_context():
        db.create_all()  # creates only the tables that are missing
        # Each part is added only if its own table is still empty, so a half-filled
        # database (for example after adding the users table later) repairs itself.
        if db.session.scalar(select(Category.id).limit(1)) is None:
            seed_products()
            click.echo("Tables created and demo data added.")
        if db.session.scalar(select(User.id).limit(1)) is None:
            seed_accounts()
            click.echo("Staff and demo accounts added.")
        elif db.session.scalar(select(Card.id).limit(1)) is None:
            click.echo("WARNING: old database. Run:  flask --app app init-db --reset")


def register_commands(app):
    @app.cli.command("export-catalog")
    def export_catalog_command():
        """Save today's products and photos as the starting data for a fresh database."""
        count, photos = export_catalog()
        click.echo(f"Saved {count} products and {photos} photos into seed_catalog/.")

    @app.cli.command("init-db")
    @click.option("--reset", is_flag=True, help="Erase all data first.")
    def init_db(reset):
        if reset:
            db.drop_all()
        prepare_database(app)
        click.echo("Database is ready.")
