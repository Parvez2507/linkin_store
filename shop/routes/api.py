"""The RESTful JSON API. Same rules as the web pages, but answers in JSON.

GET = read, POST = create, PUT/PATCH = change, DELETE = remove.
Anything that changes data needs the X-CSRFToken header.
"""
from flask import Blueprint, abort, current_app, g, jsonify, request
from flask_wtf.csrf import generate_csrf
from sqlalchemy import select
from werkzeug.datastructures import MultiDict

from ..auth_helpers import admin_required, log_in, login_required
from ..extensions import db
from ..middleware import clear_failures, record_failure, too_many_failures
from ..forms import CheckoutForm, LoginForm, ProductForm, QuantityForm, ReviewForm, StatusForm
from ..models import Category, Order, Product, Review
from ..services import (ShopError, add_to_cart, cancel_by_customer, cart_items, change_status, confirm_received,
                        delete_order, has_received, payments_for, place_order,
                        remove_from_cart, search_products, set_quantity)
from .account import delivery_data
from .admin import fill_choices, save_product
from .auth import find_user
from .store import user_review

bp = Blueprint("api", __name__, url_prefix="/api")


# ---------- helpers ----------

def read_json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "Send a JSON object.")
    return data


def validate(form_class, data, prepare=None):
    """Check JSON with the same rules as the HTML form. CSRF is checked separately."""
    values = MultiDict({key: ("true" if value else "") if isinstance(value, bool) else str(value) for key, value in data.items() if value is not None})
    form = form_class(formdata=values, meta={"csrf": False})
    if prepare:
        prepare(form)
    if not form.validate():
        response = jsonify(error="Validation failed.", fields=form.errors)
        response.status_code = 400
        abort(response)
    return form


@bp.errorhandler(ShopError)
def shop_error(error):
    return jsonify(error=str(error)), 409  # 409 = clashes with the current state


def visible_order(order_id):
    """Customers see their own orders; staff see all."""
    order = db.get_or_404(Order, order_id)
    if order.user_id != g.user.id and not g.user.is_admin:
        abort(404)
    return order


def cart_json():
    items = cart_items(g.user)
    return jsonify(
        items=[{"product_id": i.product_id, "name": i.product.name, "quantity": i.quantity,
                "line_total": i.line_total} for i in items],
        count=sum(i.quantity for i in items),
        total=sum(i.line_total for i in items),
    )


# ---------- login (for testing the API with a tool such as Postman) ----------

@bp.get("/csrf-token")
def csrf_token():
    return jsonify(csrf_token=generate_csrf())


@bp.post("/login")
def login():
    form = validate(LoginForm, read_json())
    if too_many_failures(current_app, form.email.data):
        abort(429, "Too many wrong attempts. Please wait 15 minutes.")
    user = find_user(form.email.data)
    if not user or not user.check_password(form.password.data):
        record_failure(current_app, form.email.data)
        abort(401, "Wrong email or password.")
    clear_failures(current_app, form.email.data)
    log_in(user)
    # Logging in resets the session, so hand out a new token
    g.pop("csrf_token", None)
    return jsonify(name=user.name, is_admin=user.is_admin, csrf_token=generate_csrf())


# ---------- products ----------

@bp.get("/categories")
def categories():
    rows = db.session.scalars(select(Category).order_by(Category.id))
    return jsonify([{"id": c.id, "name": c.name, "slug": c.slug} for c in rows])


@bp.get("/products")
def products():
    return jsonify([p.to_dict() for p in search_products(request.args)])


@bp.get("/products/<int:product_id>")
def product(product_id):
    return jsonify(db.get_or_404(Product, product_id).to_dict())


@bp.post("/products")
@admin_required
def product_create():
    form = validate(ProductForm, read_json(), prepare=fill_choices)
    new_product = Product()
    save_product(form, new_product)
    return jsonify(new_product.to_dict()), 201


@bp.put("/products/<int:product_id>")
@admin_required
def product_update(product_id):
    existing = db.get_or_404(Product, product_id)
    form = validate(ProductForm, read_json(), prepare=fill_choices)
    save_product(form, existing)
    return jsonify(existing.to_dict())


@bp.delete("/products/<int:product_id>")
@admin_required
def product_remove(product_id):
    db.session.delete(db.get_or_404(Product, product_id))
    db.session.commit()
    return "", 204


# ---------- reviews ----------

@bp.get("/products/<int:product_id>/reviews")
def reviews(product_id):
    return jsonify([r.to_dict() for r in db.get_or_404(Product, product_id).reviews])


@bp.post("/products/<int:product_id>/reviews")
@login_required
def review_create(product_id):
    item = db.get_or_404(Product, product_id)
    form = validate(ReviewForm, read_json())
    if not has_received(g.user, item.id):
        abort(403, "You can review an instrument after it has been delivered to you.")
    if user_review(item):
        abort(409, "You have already reviewed this instrument.")
    review = Review(user_id=g.user.id, product_id=item.id,
                    rating=form.rating.data, comment=form.comment.data)
    db.session.add(review)
    db.session.commit()
    return jsonify(review.to_dict()), 201


# ---------- cart ----------

@bp.get("/cart")
@login_required
def cart():
    return cart_json()


@bp.post("/cart/<int:product_id>")
@login_required
def cart_add(product_id):
    add_to_cart(g.user, db.get_or_404(Product, product_id))
    return cart_json(), 201


@bp.patch("/cart/<int:product_id>")
@login_required
def cart_update(product_id):
    item = db.get_or_404(Product, product_id)
    form = validate(QuantityForm, read_json())
    set_quantity(g.user, item, form.quantity.data)
    return cart_json()


@bp.delete("/cart/<int:product_id>")
@login_required
def cart_delete(product_id):
    remove_from_cart(g.user, product_id)
    return cart_json()


# ---------- money ----------

@bp.get("/wallet")
@login_required
def wallet():
    card = g.user.card
    return jsonify(card_number=card.number, balance=card.balance,
                   payments=[p.to_dict() for p in payments_for(card)])


# ---------- orders ----------

@bp.get("/orders")
@login_required
def orders():
    query = select(Order).order_by(Order.id.desc())
    if not g.user.is_admin:
        query = query.where(Order.user_id == g.user.id)
    return jsonify([o.to_dict() for o in db.session.scalars(query)])


@bp.post("/orders")
@login_required
def order_create():
    form = validate(CheckoutForm, read_json())
    new_order = place_order(g.user, delivery_data(form), form.card_number.data)
    return jsonify(new_order.to_dict()), 201


@bp.get("/orders/<int:order_id>")
@login_required
def order(order_id):
    return jsonify(visible_order(order_id).to_dict())


@bp.patch("/orders/<int:order_id>")
@login_required
def order_update(order_id):
    """Staff change the status. A customer may only cancel."""
    existing = visible_order(order_id)
    form = validate(StatusForm, read_json())
    if g.user.is_admin:
        change_status(existing, form.status.data)
    elif form.status.data == "cancelled":
        cancel_by_customer(existing)
    elif form.status.data == "delivered":
        confirm_received(existing)
    else:
        abort(403, "Customers can only cancel an order or confirm they received it.")
    return jsonify(existing.to_dict())


@bp.delete("/orders/<int:order_id>")
@admin_required
def order_remove(order_id):
    delete_order(db.get_or_404(Order, order_id))
    return "", 204
