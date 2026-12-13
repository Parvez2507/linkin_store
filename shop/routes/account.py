"""Pages for a logged-in customer: cart, checkout, order history."""
from flask import Blueprint, abort, flash, g, redirect, render_template, url_for
from sqlalchemy import select

from ..auth_helpers import login_required
from ..extensions import db
from ..forms import CheckoutForm, DeliveryForm, EmptyForm, QuantityForm
from ..models import Order, Product
from ..services import (ShopError, add_to_cart, cancel_by_customer, cart_items, confirm_received,
                        payments_for, place_order, remove_from_cart, set_quantity)

bp = Blueprint("account", __name__)

DELIVERY_FIELDS = ("full_name", "phone", "city", "address")


def delivery_data(form):
    return {name: form[name].data for name in DELIVERY_FIELDS}


def own_order(order_id):
    """Fetch an order only if it belongs to the logged-in user."""
    order = db.get_or_404(Order, order_id)
    if order.user_id != g.user.id:
        abort(404)  # pretend it does not exist
    return order


@bp.get("/cart")
@login_required
def cart():
    items = cart_items(g.user)
    total = sum(item.line_total for item in items)
    return render_template("account/cart.html", items=items, total=total, empty=EmptyForm())


@bp.post("/cart/add/<int:product_id>")
@login_required
def cart_add(product_id):
    product = db.get_or_404(Product, product_id)
    if not EmptyForm().validate_on_submit():
        abort(400)
    try:
        add_to_cart(g.user, product)
        flash(f"{product.name} added to your cart.", "success")
    except ShopError as error:
        flash(str(error), "error")
    return redirect(url_for("account.cart"))


@bp.post("/cart/update/<int:product_id>")
@login_required
def cart_update(product_id):
    product = db.get_or_404(Product, product_id)
    form = QuantityForm()
    if not form.validate_on_submit():
        flash("Quantity must be a number from 1 to 99.", "error")
    else:
        try:
            set_quantity(g.user, product, form.quantity.data)
            flash("Cart updated.", "success")
        except ShopError as error:
            flash(str(error), "error")
    return redirect(url_for("account.cart"))


@bp.post("/cart/remove/<int:product_id>")
@login_required
def cart_remove(product_id):
    if not EmptyForm().validate_on_submit():
        abort(400)
    remove_from_cart(g.user, product_id)
    return redirect(url_for("account.cart"))


@bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items = cart_items(g.user)
    if not items:
        flash("Your cart is empty.", "info")
        return redirect(url_for("store.catalogue"))

    form = CheckoutForm()
    if form.validate_on_submit():
        try:
            order = place_order(g.user, delivery_data(form), form.card_number.data)
        except ShopError as error:
            flash(str(error), "error")
            return redirect(url_for("account.cart"))
        flash("Paid with demo money. Your order is waiting for the shop.", "success")
        return redirect(url_for("account.order_page", order_id=order.id))

    total = sum(item.line_total for item in items)
    return render_template("account/checkout.html", form=form, items=items, total=total)


@bp.get("/profile")
@login_required
def profile():
    orders = db.session.scalars(
        select(Order).where(Order.user_id == g.user.id).order_by(Order.id.desc())
    ).all()
    return render_template("account/profile.html", orders=orders,
                           payments=payments_for(g.user.card))


@bp.get("/orders/<int:order_id>")
@login_required
def order_page(order_id):
    return render_template("account/order.html", order=own_order(order_id), empty=EmptyForm())


@bp.route("/orders/<int:order_id>/edit", methods=["GET", "POST"])
@login_required
def order_edit(order_id):
    """The customer may change the delivery details until the order is packed."""
    order = own_order(order_id)
    if order.status != "placed":
        flash("This order can no longer be changed.", "error")
        return redirect(url_for("account.order_page", order_id=order.id))

    form = DeliveryForm(obj=order)  # pre-fills the boxes
    if form.validate_on_submit():
        for name, value in delivery_data(form).items():
            setattr(order, name, value)
        db.session.commit()
        flash("Delivery details saved.", "success")
        return redirect(url_for("account.order_page", order_id=order.id))
    return render_template("account/order_edit.html", form=form, order=order)


@bp.post("/orders/<int:order_id>/received")
@login_required
def order_received(order_id):
    order = own_order(order_id)
    if not EmptyForm().validate_on_submit():
        abort(400)
    try:
        confirm_received(order)
        flash("Thank you! You can now review your instrument.", "success")
    except ShopError as error:
        flash(str(error), "error")
    return redirect(url_for("account.order_page", order_id=order_id))


@bp.post("/orders/<int:order_id>/cancel")
@login_required
def order_cancel(order_id):
    order = own_order(order_id)
    if not EmptyForm().validate_on_submit():
        abort(400)
    try:
        cancel_by_customer(order)
        flash("Order cancelled. The money is back on your card.", "success")
    except ShopError as error:
        flash(str(error), "error")
    return redirect(url_for("account.order_page", order_id=order_id))
