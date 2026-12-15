"""The database tables, written as Python classes (one class = one table)."""
from datetime import datetime, timezone

from flask import url_for
from sqlalchemy import CheckConstraint, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

ORDER_STATUSES = ["placed", "accepted", "shipped", "delivered", "cancelled"]
# What people read on screen
STATUS_LABELS = {"placed": "Waiting for the shop", "accepted": "Accepted by the shop",
                 "shipped": "On the way", "delivered": "Delivered", "cancelled": "Cancelled"}
# An order only moves forward, one step at a time
NEXT_STATUS = {"placed": "accepted", "accepted": "shipped", "shipped": "delivered"}

DEMO_CARD_NUMBER = "0000 1111 2222 3333"  # invented: every demo card shows this number
STARTING_BALANCE = 30_000_000             # so'm given to each new customer


def now():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    password_hash = db.Column(db.String(256), nullable=False)  # never the real password
    is_admin = db.Column(db.Boolean, nullable=False, default=False)

    orders = db.relationship("Order", back_populates="user")
    card = db.relationship("Card", back_populates="user", uselist=False)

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
    reviews = db.relationship("Review", back_populates="product",
                              cascade="all, delete-orphan",
                              order_by="Review.created_at.desc()")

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


class CartItem(db.Model):
    """The cart lives in the database, so it survives logging out."""
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="one_row_per_product"),
        CheckConstraint("quantity > 0", name="cart_quantity_positive"),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"),
                           nullable=False)
    quantity = db.Column(db.Integer, nullable=False)

    product = db.relationship("Product")

    @property
    def line_total(self):
        return self.product.price * self.quantity


class Order(db.Model):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("status IN ('placed','accepted','shipped','delivered','cancelled')",
                        name="known_status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now)
    status = db.Column(db.String(20), nullable=False, default="placed")
    full_name = db.Column(db.String(80), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    city = db.Column(db.String(60), nullable=False)
    address = db.Column(db.String(200), nullable=False)

    user = db.relationship("User", back_populates="orders")
    items = db.relationship("OrderItem", cascade="all, delete-orphan")
    events = db.relationship("OrderEvent", cascade="all, delete-orphan",
                             order_by="OrderEvent.id")

    @property
    def status_label(self):
        return STATUS_LABELS[self.status]

    @property
    def total(self):
        # Worked out from the lines, not stored twice
        return sum(item.unit_price * item.quantity for item in self.items)

    def to_dict(self):
        return {
            "id": self.id, "status": self.status, "total": self.total,
            "status_label": self.status_label,
            "history": [{"status": e.status, "at": e.created_at.isoformat()} for e in self.events],
            "created_at": self.created_at.isoformat(), "full_name": self.full_name,
            "phone": self.phone, "city": self.city, "address": self.address,
            "items": [{"product_id": i.product_id, "name": i.product_name,
                       "unit_price": i.unit_price, "quantity": i.quantity} for i in self.items],
        }


class OrderItem(db.Model):
    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="order_quantity_positive"),)
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"),
                         nullable=False)
    # If a product is later deleted, the old order must still make sense
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="SET NULL"))
    # Copies of name and price AT THE TIME OF PURCHASE (a receipt never changes)
    product_name = db.Column(db.String(120), nullable=False)
    unit_price = db.Column(db.Integer, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)


class OrderEvent(db.Model):
    """One line of an order's history: which status, and when."""
    __tablename__ = "order_events"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"),
                         nullable=False)
    status = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now)


class Card(db.Model):
    """A pretend bank card. The admin's card is the shop's account."""
    __tablename__ = "cards"
    __table_args__ = (CheckConstraint("balance >= 0", name="balance_not_negative"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
                        nullable=False, unique=True)  # one card per user
    number = db.Column(db.String(19), nullable=False, default=DEMO_CARD_NUMBER)
    balance = db.Column(db.BigInteger, nullable=False, default=0)

    user = db.relationship("User", back_populates="card")


class Payment(db.Model):
    """Every movement of money. Rows are added, never changed."""
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("kind IN ('payment','refund')", name="known_kind"),
    )
    id = db.Column(db.Integer, primary_key=True)
    # Kept even if the order is deleted later
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id", ondelete="SET NULL"))
    from_card_id = db.Column(db.Integer, db.ForeignKey("cards.id"), nullable=False)
    to_card_id = db.Column(db.Integer, db.ForeignKey("cards.id"), nullable=False)
    amount = db.Column(db.BigInteger, nullable=False)
    kind = db.Column(db.String(10), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now)

    def to_dict(self):
        return {"id": self.id, "order_id": self.order_id, "kind": self.kind,
                "amount": self.amount, "created_at": self.created_at.isoformat()}


class Review(db.Model):
    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="one_review_each"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"),
                           nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(600), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=now)

    user = db.relationship("User")
    product = db.relationship("Product", back_populates="reviews")

    def to_dict(self):
        return {"id": self.id, "author": self.user.name, "rating": self.rating,
                "comment": self.comment, "created_at": self.created_at.isoformat()}
