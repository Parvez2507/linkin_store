"""The RESTful JSON API. Same rules as the web pages, but answers in JSON.

GET = read, POST = create, PUT/PATCH = change, DELETE = remove.
Anything that changes data needs the X-CSRFToken header.
"""
from flask import abort, Blueprint, current_app, g, jsonify, request
from flask_wtf.csrf import generate_csrf
from sqlalchemy import select
from werkzeug.datastructures import MultiDict

from ..auth_helpers import log_in
from ..extensions import db
from ..forms import LoginForm
from ..middleware import clear_failures, record_failure, too_many_failures
from ..models import Category, Product
from ..services import search_products
from .auth import find_user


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
