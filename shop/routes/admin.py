"""Staff pages: manage products and orders."""
from werkzeug.datastructures import FileStorage
from flask import Blueprint, abort, flash, redirect, render_template, url_for
from sqlalchemy import select

from ..auth_helpers import admin_required
from ..extensions import db
from ..forms import EmptyForm, ProductForm, StatusForm
from ..models import Brand, Category, Order, Product
from ..services import (ShopError, allowed_changes, change_status, delete_order,
                        find_or_create_brand, make_photo, payments_for, set_photo, shop_card)

bp = Blueprint("admin", __name__, url_prefix="/admin")


def fill_choices(form):
    """The category and brand drop-downs come from the database."""
    form.category_id.choices = [
        (c.id, c.name) for c in db.session.scalars(select(Category).order_by(Category.id))]
    form.brand_id.choices = [
        (b.id, b.name) for b in db.session.scalars(select(Brand).order_by(Brand.name))]
    form.brand_id.choices.append((0, "+ New brand…"))  # 0 means "create a new one"
    return form


def save_product(form, product):
    """Copy the form into the product. Raises ShopError if the photo is bad."""
    # When editing, WTForms pre-fills this box with the product's EXISTING photo.
    # Only a file the staff member really chose counts as an upload.
    chosen = form.photo.data if isinstance(form.photo.data, FileStorage) else None
    photo = make_photo(chosen) if chosen else None  # check before changing anything
    for name in ("name", "description", "price", "stock", "image", "category_id"):
        setattr(product, name, form[name].data)
    if form.brand_id.data == 0:
        product.brand_id = find_or_create_brand(form.new_brand.data).id
    else:
        product.brand_id = form.brand_id.data
    if photo:
        set_photo(product, photo)
    elif form.remove_photo.data:
        product.photo = None
    db.session.add(product)
    db.session.commit()


def product_form_page(form, product, title):
    """Shared by "add" and "edit"."""
    if form.validate_on_submit():
        try:
            save_product(form, product)
        except ShopError as error:
            flash(str(error), "error")
        else:
            flash("Product saved.", "success")
            return redirect(url_for("admin.dashboard"))
    return render_template("admin/product_form.html", form=form, title=title, product=product)


@bp.get("/")
@admin_required
def dashboard():
    products = db.session.scalars(select(Product).order_by(Product.id)).all()
    orders = db.session.scalars(select(Order).order_by(Order.id.desc())).all()
    card = shop_card()
    return render_template("admin/dashboard.html", products=products, orders=orders,
                           card=card, payments=payments_for(card), empty=EmptyForm())


@bp.route("/products/new", methods=["GET", "POST"])
@admin_required
def product_new():
    return product_form_page(fill_choices(ProductForm()), Product(), "Add a product")


@bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def product_edit(product_id):
    product = db.get_or_404(Product, product_id)
    return product_form_page(fill_choices(ProductForm(obj=product)), product, "Edit product")


@bp.post("/products/<int:product_id>/delete")
@admin_required
def product_delete(product_id):
    product = db.get_or_404(Product, product_id)
    if not EmptyForm().validate_on_submit():
        abort(400)
    db.session.delete(product)
    db.session.commit()
    flash("Product deleted. Old orders keep their record of it.", "success")
    return redirect(url_for("admin.dashboard"))


@bp.route("/orders/<int:order_id>", methods=["GET", "POST"])
@admin_required
def order_manage(order_id):
    order = db.get_or_404(Order, order_id)
    form = StatusForm()
    if form.validate_on_submit():
        try:
            change_status(order, form.status.data)
            flash(f"Order is now: {order.status_label}.", "success")
        except ShopError as error:
            flash(str(error), "error")
        return redirect(url_for("admin.order_manage", order_id=order_id))
    return render_template("admin/order.html", order=order, form=form,
                           choices=allowed_changes(order.status), empty=EmptyForm())


@bp.post("/orders/<int:order_id>/delete")
@admin_required
def order_delete(order_id):
    order = db.get_or_404(Order, order_id)
    if not EmptyForm().validate_on_submit():
        abort(400)
    try:
        delete_order(order)
        flash("Order deleted.", "success")
    except ShopError as error:
        flash(str(error), "error")
        return redirect(url_for("admin.order_manage", order_id=order_id))
    return redirect(url_for("admin.dashboard"))
