"""The shop's rules (cart, orders, search). Web pages and the API both use these."""
from io import BytesIO
from time import time_ns

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, or_, select

from .extensions import db
from .models import (NEXT_STATUS, STARTING_BALANCE, Brand, CartItem, Card, Category, Order,
                     OrderEvent, OrderItem, Payment, Product, ProductImage, User)


class ShopError(Exception):
    """A rule was broken, e.g. not enough stock. The message is shown to the user."""


# ---------- catalogue ----------

def to_number(value):
    """Turn text from the address bar into a whole number, or None if it is not one."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= 2_000_000_000 else None


def search_products(args):
    """Apply search and filters. SQLAlchemy sends values separately (no SQL injection)."""
    query = select(Product).join(Category).join(Brand).order_by(Category.id, Product.name)

    words = args.get("q", "").replace("\x00", "").strip()[:80]
    if words:
        query = query.where(or_(Product.name.icontains(words, autoescape=True),
                                Product.description.icontains(words, autoescape=True),
                                Brand.name.icontains(words, autoescape=True)))
    if args.get("category"):
        query = query.where(Category.slug == args["category"].replace("\x00", ""))
    brand_id = to_number(args.get("brand"))
    if brand_id is not None:
        query = query.where(Product.brand_id == brand_id)
    min_price = to_number(args.get("min_price"))
    if min_price is not None:
        query = query.where(Product.price >= min_price)
    max_price = to_number(args.get("max_price"))
    if max_price is not None:
        query = query.where(Product.price <= max_price)

    return db.session.scalars(query).all()


# ---------- cart ----------

def cart_items(user):
    return db.session.scalars(
        select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.id)
    ).all()


def find_cart_item(user, product_id):
    return db.session.scalar(
        select(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == product_id)
    )


def set_quantity(user, product, quantity):
    """Create or update one cart line, never going past the stock we have."""
    if user.is_admin:
        raise ShopError("The staff account cannot buy from its own shop.")
    if quantity > product.stock:
        raise ShopError(f"Only {product.stock} of {product.name} in stock.")
    item = find_cart_item(user, product.id)
    if item is None:
        item = CartItem(user_id=user.id, product_id=product.id)
        db.session.add(item)
    item.quantity = quantity
    db.session.commit()


def add_to_cart(user, product, quantity=1):
    item = find_cart_item(user, product.id)
    already = item.quantity if item else 0
    set_quantity(user, product, already + quantity)


def remove_from_cart(user, product_id):
    item = find_cart_item(user, product_id)
    if item:
        db.session.delete(item)
        db.session.commit()


# ---------- money ----------

def create_card(user):
    """Every new user gets a card. The shop (admin) starts empty."""
    user.card = Card(balance=0 if user.is_admin else STARTING_BALANCE)


def shop_card():
    """The first admin's card is where the shop's money goes."""
    return db.session.scalar(
        select(Card).join(User).where(User.is_admin).order_by(User.id).limit(1))


def transfer(sender, receiver, amount, order, kind):
    """Move money between two cards and write it down. The caller commits."""
    # Lock both rows (always lowest id first) and re-read the latest balances
    for card in sorted((sender, receiver), key=lambda c: c.id):
        db.session.refresh(card, with_for_update=True)
    if sender.balance < amount:
        raise ShopError("Not enough money on the card.")
    sender.balance -= amount
    receiver.balance += amount
    db.session.add(Payment(order_id=order.id, from_card_id=sender.id,
                           to_card_id=receiver.id, amount=amount, kind=kind))


def payments_for(card):
    """Money in and out of one card, newest first."""
    return db.session.scalars(
        select(Payment).where(or_(Payment.from_card_id == card.id, Payment.to_card_id == card.id))
        .order_by(Payment.id.desc())).all()


# ---------- orders ----------

def lock_product(product_id):
    """Lock the product's row so two buyers cannot take the last item together."""
    return db.session.scalar(
        select(Product).where(Product.id == product_id)
        .with_for_update().execution_options(populate_existing=True)
    )


def only_digits(text):
    return "".join(ch for ch in text if ch.isdigit())


def place_order(user, delivery, card_number):
    """Take stock, take money, create the order. All of it is saved together, or nothing."""
    if user.is_admin:
        raise ShopError("The staff account cannot buy from its own shop.")
    if only_digits(card_number) != only_digits(user.card.number):
        raise ShopError("That is not your card number.")
    items = sorted(cart_items(user), key=lambda item: item.product_id)
    if not items:
        raise ShopError("Your cart is empty.")

    try:
        order = Order(user_id=user.id, **delivery)
        for item in items:
            product = lock_product(item.product_id)
            if item.quantity > product.stock:
                raise ShopError(f"Only {product.stock} of {product.name} left. "
                                "Please update your cart.")
            product.stock -= item.quantity
            order.items.append(OrderItem(product_id=product.id, product_name=product.name,
                                         unit_price=product.price, quantity=item.quantity))
            db.session.delete(item)
        order.events.append(OrderEvent(status="placed"))
        db.session.add(order)
        db.session.flush()  # gives the order its id, without saving for good yet
        transfer(user.card, shop_card(), order.total, order, "payment")
        db.session.commit()
    except ShopError:
        db.session.rollback()  # undo the stock changes too
        raise
    return order


def lock_order(order):
    """Re-read the order with a lock, so it cannot be cancelled (and refunded) twice."""
    db.session.refresh(order, with_for_update=True)


def return_stock(order):
    for item in sorted(order.items, key=lambda i: i.product_id or 0):
        if item.product_id:
            lock_product(item.product_id).stock += item.quantity


def allowed_changes(status):
    """What staff may do next with an order in this status."""
    if status == "shipped":  # only the customer can say "I received it"
        return ["cancelled"]
    if status not in NEXT_STATUS:  # delivered and cancelled are final
        return []
    return [NEXT_STATUS[status], "cancelled"]


def apply_status(order, new_status):
    """Change a locked order. Cancelling returns the goods and the money."""
    if new_status == "cancelled":
        return_stock(order)
        transfer(shop_card(), order.user.card, order.total, order, "refund")
    order.status = new_status
    order.events.append(OrderEvent(status=new_status))
    db.session.commit()


def change_status(order, new_status):
    """Used by staff."""
    lock_order(order)
    if new_status not in allowed_changes(order.status):
        db.session.rollback()
        raise ShopError("That step is not possible for this order.")
    apply_status(order, new_status)


def cancel_by_customer(order):
    lock_order(order)
    if order.status != "placed":
        db.session.rollback()
        raise ShopError("The shop has already accepted this order, so it cannot be cancelled.")
    apply_status(order, "cancelled")


def confirm_received(order):
    """The customer says the parcel arrived. This unlocks reviews."""
    lock_order(order)
    if order.status != "shipped":
        db.session.rollback()
        raise ShopError("You can confirm only an order that is on the way.")
    apply_status(order, "delivered")


def delete_order(order):
    """Only cancelled orders (already refunded) may be removed."""
    lock_order(order)
    if order.status != "cancelled":
        db.session.rollback()
        raise ShopError("Cancel the order first. Only cancelled orders can be deleted.")
    db.session.delete(order)
    db.session.commit()


# ---------- reviews ----------

def has_received(user, product_id):
    """True only if this user bought the product AND it was delivered."""
    found = db.session.scalar(
        select(func.count()).select_from(OrderItem).join(Order, OrderItem.order_id == Order.id)
        .where(Order.user_id == user.id, Order.status == "delivered",
               OrderItem.product_id == product_id))
    return found > 0


# ---------- product photos and brands ----------

def make_photo(upload):
    """Check an uploaded file really is a picture, crop it to a square and save a clean JPEG."""
    try:
        picture = Image.open(upload.stream)
        if picture.format not in ("JPEG", "PNG", "WEBP") or picture.width * picture.height > 40_000_000:
            raise ShopError("Use a JPG, PNG or WEBP photo of a normal size.")
        picture = ImageOps.exif_transpose(picture).convert("RGBA")  # turn phone photos upright
        side = min(picture.width, picture.height, 900)
        picture = ImageOps.fit(picture, (side, side))  # cuts equal strips off the longer edges
        white = Image.new("RGB", picture.size, "white")
        white.paste(picture, mask=picture.getchannel("A"))
        output = BytesIO()
        white.save(output, "JPEG", quality=85)  # re-saving drops hidden data such as location
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ShopError("That file is not a picture we can read.") from None
    return output.getvalue()


def set_photo(product, data):
    if product.photo is None:
        product.photo = ProductImage()
    product.photo.data = data
    product.photo.version = time_ns()


def find_or_create_brand(name):
    brand = db.session.scalar(select(Brand).where(func.lower(Brand.name) == name.lower()))
    if brand is None:
        brand = Brand(name=name)
        db.session.add(brand)
        db.session.flush()
    return brand
