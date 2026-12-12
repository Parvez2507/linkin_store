"""The database tables, written as Python classes (one class = one table)."""
from flask import url_for
from sqlalchemy import CheckConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    password_hash = db.Column(db.String(256), nullable=False)  # never the real password
    is_admin = db.Column(db.Boolean, nullable=False, default=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Category(db.Model):
    __tablename__ = "categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True)
    slug = db.Column(db.String(50), nullable=False, unique=True)  # used in web addresses


class Brand(db.Model):
    __tablename__ = "brands"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True)


class Product(db.Model):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("stock >= 0", name="stock_not_negative"),
    )
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Integer, nullable=False)  # whole so'm, so no rounding errors
    stock = db.Column(db.Integer, nullable=False, default=0)
    image = db.Column(db.String(100), nullable=False)  # file name inside static/img
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id"), nullable=False)

    category = db.relationship("Category")
    photo = db.relationship("ProductImage", uselist=False, cascade="all, delete-orphan")
    brand = db.relationship("Brand")

    @property
    def image_url(self):
        """The uploaded photo if there is one, otherwise the drawing."""
        if self.photo:
            # "v" changes with each new photo, so the browser does not show the old one
            return url_for("store.product_photo", product_id=self.id, v=self.photo.version)
        return url_for("static", filename="img/" + self.image)

    def to_dict(self):
        """The shape of a product in the JSON API."""
        return {
            "id": self.id, "name": self.name, "description": self.description,
            "price": self.price, "stock": self.stock, "image": self.image, "image_url": self.image_url,
            "category": self.category.name, "category_id": self.category_id,
            "brand": self.brand.name, "brand_id": self.brand_id,
        }


class ProductImage(db.Model):
    """A photo uploaded by staff. Kept in the database, so a host restart cannot lose it."""
    __tablename__ = "product_images"
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"),
                           primary_key=True)
    data = db.deferred(db.Column(db.LargeBinary, nullable=False))  # loaded only when shown
    version = db.Column(db.BigInteger, nullable=False)
