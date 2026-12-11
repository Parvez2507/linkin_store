"""The RESTful JSON API. Same rules as the web pages, but answers in JSON.

GET = read, POST = create, PUT/PATCH = change, DELETE = remove.
Anything that changes data needs the X-CSRFToken header.
"""
from flask import Blueprint, jsonify, request
from sqlalchemy import select

from ..extensions import db
from ..models import Category, Product
from ..services import search_products


bp = Blueprint("api", __name__, url_prefix="/api")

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
