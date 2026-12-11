"""The shop's rules (cart, orders, search). Web pages and the API both use these."""
from io import BytesIO
from time import time_ns

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import or_, select

from .extensions import db
from .models import Brand, Category, Product, ProductImage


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

# ---------- product photos ----------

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
