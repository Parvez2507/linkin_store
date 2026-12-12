"""Run with:  pytest"""
from io import BytesIO
from types import SimpleNamespace

from PIL import Image
from sqlalchemy import select

from shop.extensions import db
from shop.models import Product, User
from shop.services import make_photo, set_photo


def test_public_pages_load(visitor):
    for address in ("/", "/shop", "/product/1", "/login", "/register", "/health"):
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


def test_password_is_hashed(app, visitor):
    visitor.post("/register", data={"name": "New Person", "email": "New@Example.com",
                                    "password": "secret-pass", "confirm": "secret-pass"})
    with app.app_context():
        user = db.session.query(User).filter_by(email="new@example.com").one()
        assert user.password_hash != "secret-pass"
        assert user.check_password("secret-pass")


def test_wrong_password_and_open_redirect(visitor):
    bad = {"email": "demo@linkin.example", "password": "wrong-password"}
    assert b"Wrong email or password" in visitor.post("/login", data=bad).data
    good = {"email": "demo@linkin.example", "password": "test-demo-pass"}
    response = visitor.post("/login?next=//evil.example", data=good)
    assert response.headers["Location"] == "/"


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


def test_common_password_refused(visitor):
    page = visitor.post("/register", data={"name": "Weak", "email": "w@example.com",
                                           "password": "12345678", "confirm": "12345678"})
    assert b"too common" in page.data


def test_login_is_blocked_after_five_wrong_passwords(visitor):
    bad = {"email": "demo@linkin.example", "password": "wrong-password"}
    for _ in range(5):
        assert visitor.post("/api/login", json=bad).status_code == 401
    good = {"email": "demo@linkin.example", "password": "test-demo-pass"}
    assert visitor.post("/api/login", json=good).status_code == 429  # even the right one waits
    assert visitor.post("/login", data=good).status_code == 429


def test_security_headers_present(visitor):
    headers = visitor.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_forms_carry_browser_rules(visitor):
    page = visitor.get("/register").get_data(as_text=True)
    assert 'type="email"' in page and "minlength=\"8\"" in page and "required" in page
