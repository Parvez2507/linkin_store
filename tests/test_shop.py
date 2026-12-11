"""Run with:  pytest"""
from io import BytesIO
from types import SimpleNamespace

from PIL import Image
from sqlalchemy import select

from shop.extensions import db
from shop.models import Product
from shop.services import make_photo, set_photo


def test_public_pages_load(visitor):
    for address in ("/", "/shop", "/product/1", "/health"):
        assert visitor.get(address).status_code == 200, address
    assert visitor.get("/product/999").status_code == 404


def test_search_and_filters(visitor):
    assert len(visitor.get("/api/products").get_json()) == 14
    assert len(visitor.get("/api/products?category=drums").get_json()) == 3
    cheap = visitor.get("/api/products?max_price=100000").get_json()
    assert [p["name"] for p in cheap] == ["Apricot Pick Tin"]
    # an SQL injection attempt is treated as ordinary text
    assert visitor.get("/api/products?q=' OR 1=1 --").get_json() == []
    assert visitor.get("/shop?brand=abc&min_price=-5").status_code == 200


def test_catalog_export_and_import_round_trip(app, tmp_path, monkeypatch):
    """What staff changed in the shop can be exported and becomes the new starting data."""
    from shop import seed
    monkeypatch.setattr(seed, "CATALOG_FOLDER", tmp_path)
    monkeypatch.setattr(seed, "CATALOG_FILE", tmp_path / "catalog.json")
    monkeypatch.setattr(seed, "PHOTO_FOLDER", tmp_path / "photos")
    with app.app_context():
        product = db.session.get(Product, 1)
        product.name = "Renamed Guitar"
        picture = BytesIO()
        Image.new("RGB", (1200, 600), "green").save(picture, "PNG")
        picture.seek(0)
        set_photo(product, make_photo(SimpleNamespace(stream=picture)))
        db.session.commit()
        assert seed.export_catalog() == (14, 1)

        db.session.remove()  # release the open transaction, or drop_all waits forever
        db.drop_all()
        db.create_all()
        seed.seed_data()
        first = db.session.scalars(select(Product).order_by(Product.id)).first()
        assert first.name == "Renamed Guitar"
        assert Image.open(BytesIO(first.photo.data)).size == (600, 600)
