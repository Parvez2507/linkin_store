"""Public pages: home, catalogue, product."""
from flask import Blueprint, render_template, request, Response
from sqlalchemy import select

from ..extensions import db
from ..forms import EmptyForm
from ..models import Brand, Category, Product, ProductImage
from ..services import search_products


bp = Blueprint("store", __name__)


def all_categories():
    return db.session.scalars(select(Category).order_by(Category.id)).all()


@bp.get("/")
def home():
    newest = db.session.scalars(select(Product).order_by(Product.id.desc()).limit(4)).all()
    return render_template("shop/home.html", categories=all_categories(), products=newest)


@bp.get("/shop")
def catalogue():
    brands = db.session.scalars(select(Brand).order_by(Brand.name)).all()
    return render_template("shop/catalogue.html", products=search_products(request.args),
                           categories=all_categories(), brands=brands, args=request.args)


@bp.get("/product-photo/<int:product_id>")
def product_photo(product_id):
    """Sends an uploaded photo from the database to the browser."""
    photo = db.get_or_404(ProductImage, product_id)
    response = Response(photo.data, mimetype="image/jpeg")
    response.headers["Cache-Control"] = "public, max-age=86400"  # browser keeps it for a day
    return response


@bp.get("/product/<int:product_id>")
def product_page(product_id):
    return render_template("shop/product.html", product=db.get_or_404(Product, product_id),
                           empty=EmptyForm())
