"""Public pages."""
from flask import Blueprint, render_template, url_for


bp = Blueprint("store", __name__)


# Day 1: the shop is still just a page, so the data is written by hand here.
# On day 2 it moves into the database.
CATEGORIES = [{"name": "Guitars", "slug": "guitars"}, {"name": "Keyboards", "slug": "keyboards"},
              {"name": "Drums", "slug": "drums"}, {"name": "Accessories", "slug": "accessories"}]


def sample_products():
    """Four example products so we can design the cards."""
    def card(name, brand, price, stock, drawing):
        return {"name": name, "brand": {"name": brand}, "price": price, "stock": stock,
                "image_url": url_for("static", filename=f"img/{drawing}.svg")}
    return [card("Orchard Dreadnought", "Chinar", 3_200_000, 6, "acoustic"),
            card("Silk Road Synth", "Samar Audio", 6_300_000, 5, "synth"),
            card("Teahouse Cajon", "Chinar", 890_000, 8, "cajon"),
            card("Studio Closed Headphones", "Samar Audio", 780_000, 11, "headphones")]


@bp.get("/")
def home():
    return render_template("shop/home.html", categories=CATEGORIES, products=sample_products())
