"""Public pages: home, catalogue, product, reviews."""
from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select

from ..auth_helpers import login_required
from ..extensions import db
from ..forms import EmptyForm, ReviewForm
from ..models import Brand, Category, Product, ProductImage, Review
from ..services import has_received, search_products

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


def user_review(product):
    """The logged-in user's own review of this product, if there is one."""
    if g.user is None:
        return None
    return db.session.scalar(select(Review).where(Review.user_id == g.user.id,
                                                  Review.product_id == product.id))


def show_product(product, form, status=200):
    can_review = g.user is not None and has_received(g.user, product.id)
    ratings = [review.rating for review in product.reviews]
    average = round(sum(ratings) / len(ratings), 1) if ratings else None
    return render_template("shop/product.html", product=product, form=form, average=average,
                           mine=user_review(product), can_review=can_review,
                           empty=EmptyForm()), status


@bp.get("/product-photo/<int:product_id>")
def product_photo(product_id):
    """Sends an uploaded photo from the database to the browser."""
    photo = db.get_or_404(ProductImage, product_id)
    response = Response(photo.data, mimetype="image/jpeg")
    response.headers["Cache-Control"] = "public, max-age=86400"  # browser keeps it for a day
    return response


@bp.get("/product/<int:product_id>")
def product_page(product_id):
    return show_product(db.get_or_404(Product, product_id), ReviewForm())


@bp.post("/product/<int:product_id>/review")
@login_required
def add_review(product_id):
    product = db.get_or_404(Product, product_id)
    form = ReviewForm()
    if not has_received(g.user, product.id):
        abort(403, "You can review an instrument after it has been delivered to you.")
    if user_review(product):
        flash("You have already reviewed this instrument.", "error")
    elif not form.validate_on_submit():
        return show_product(product, form, 400)
    else:
        db.session.add(Review(user_id=g.user.id, product_id=product.id,
                              rating=form.rating.data, comment=form.comment.data))
        db.session.commit()
        flash("Thank you for your review.", "success")
    return redirect(url_for("store.product_page", product_id=product.id))


@bp.post("/review/<int:review_id>/delete")
@login_required
def delete_review(review_id):
    review = db.get_or_404(Review, review_id)
    if review.user_id != g.user.id and not g.user.is_admin:
        abort(403, "You can only delete your own review.")
    if not EmptyForm().validate_on_submit():
        abort(400)
    product_id = review.product_id
    db.session.delete(review)
    db.session.commit()
    flash("Review deleted.", "success")
    return redirect(url_for("store.product_page", product_id=product_id))
