"""Run with:  pytest"""
from io import BytesIO
from types import SimpleNamespace

from PIL import Image

from shop.extensions import db
from sqlalchemy import select

from shop.models import Product, User
from shop.services import make_photo, set_photo

DELIVERY = {"full_name": "Demo Customer", "phone": "+998 90 123 45 67",
            "city": "Tashkent", "address": "1 Example Street",
            "card_number": "0000 1111 2222 3333"}
NEW_PRODUCT = {"name": "Test Ukulele", "description": "A small four string instrument.",
               "price": 500000, "stock": 3, "image": "acoustic.svg",
               "category_id": 1, "brand_id": 1}


def stock_of(client, product_id):
    return client.get(f"/api/products/{product_id}").get_json()["stock"]


def place_order(client, quantity=2):
    client.post("/api/cart/1")
    client.patch("/api/cart/1", json={"quantity": quantity})
    return client.post("/api/orders", json=DELIVERY)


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


def test_permissions(visitor, customer):
    assert visitor.get("/cart").status_code == 302  # sent to the login page
    assert visitor.get("/api/orders").status_code == 401
    assert customer.get("/admin/").status_code == 403
    assert customer.post("/api/products", json=NEW_PRODUCT).status_code == 403


def test_product_crud(admin):
    created = admin.post("/api/products", json=NEW_PRODUCT)
    assert created.status_code == 201
    address = f"/api/products/{created.get_json()['id']}"
    updated = admin.put(address, json={**NEW_PRODUCT, "stock": 0})
    assert updated.get_json()["stock"] == 0
    assert admin.delete(address).status_code == 204
    assert admin.get(address).status_code == 404


def test_validation(admin):
    response = admin.post("/api/products", json={**NEW_PRODUCT, "price": -1, "name": "  "})
    assert response.status_code == 400
    assert {"price", "name"} <= set(response.get_json()["fields"])


def test_cart_survives_logout(app, customer):
    customer.post("/api/cart/1")
    customer.post("/logout")
    customer.post("/api/login", json={"email": "demo@linkin.example",
                                      "password": "test-demo-pass"})
    assert customer.get("/api/cart").get_json()["count"] == 1


def test_cannot_buy_more_than_stock(customer):
    customer.post("/api/cart/1")
    assert customer.patch("/api/cart/1", json={"quantity": 99}).status_code == 409


def balance(client):
    return client.get("/api/wallet").get_json()["balance"]


def deliver(admin, customer, order_id):
    """Staff accept and ship; the customer confirms the parcel arrived."""
    for status in ("accepted", "shipped"):
        assert admin.patch(f"/api/orders/{order_id}", json={"status": status}).status_code == 200
    assert customer.patch(f"/api/orders/{order_id}", json={"status": "delivered"}).status_code == 200


def test_money_and_stock_move_when_paying(customer, admin):
    stock, money = stock_of(customer, 1), balance(customer)
    order = place_order(customer).get_json()
    assert order["total"] == 2 * order["items"][0]["unit_price"]
    assert stock_of(customer, 1) == stock - 2
    assert balance(customer) == money - order["total"]
    assert balance(admin) == order["total"]
    assert customer.get("/api/cart").get_json()["count"] == 0


def test_cancel_refunds_once(customer, admin):
    stock, money = stock_of(customer, 1), balance(customer)
    address = f"/api/orders/{place_order(customer).get_json()['id']}"
    assert admin.delete(address).status_code == 409  # must be cancelled first
    assert customer.patch(address, json={"status": "shipped"}).status_code == 403
    assert customer.patch(address, json={"status": "cancelled"}).status_code == 200
    assert customer.patch(address, json={"status": "cancelled"}).status_code == 409
    assert (stock_of(customer, 1), balance(customer), balance(admin)) == (stock, money, 0)
    assert admin.delete(address).status_code == 204


def test_delivery_goes_one_step_at_a_time(customer, admin):
    order_id = place_order(customer).get_json()["id"]
    address = f"/api/orders/{order_id}"
    assert admin.patch(address, json={"status": "delivered"}).status_code == 409
    admin.patch(address, json={"status": "accepted"})
    assert customer.patch(address, json={"status": "cancelled"}).status_code == 409
    admin.patch(address, json={"status": "shipped"})
    assert admin.patch(address, json={"status": "delivered"}).status_code == 409  # not staff's step
    assert customer.patch(address, json={"status": "delivered"}).status_code == 200
    assert admin.patch(address, json={"status": "cancelled"}).status_code == 409
    history = customer.get(address).get_json()["history"]
    assert [h["status"] for h in history] == ["placed", "accepted", "shipped", "delivered"]


def test_wrong_card_or_no_money_changes_nothing(customer):
    stock, money = stock_of(customer, 5), balance(customer)
    customer.post("/api/cart/1")
    wrong = {**DELIVERY, "card_number": "9999 9999 9999 9999"}
    assert customer.post("/api/orders", json=wrong).status_code == 409
    customer.delete("/api/cart/1")
    # two pianos, a drum kit, bass guitars: more than 30 000 000
    for product_id, quantity in ((5, 2), (8, 2), (4, 1)):
        customer.post(f"/api/cart/{product_id}")
        customer.patch(f"/api/cart/{product_id}", json={"quantity": quantity})
    response = customer.post("/api/orders", json=DELIVERY)
    assert response.status_code == 409 and "money" in response.get_json()["error"]
    assert (stock_of(customer, 5), balance(customer)) == (stock, money)
    assert customer.get("/api/orders").get_json() == []


def test_staff_cannot_buy(admin):
    assert admin.post("/api/cart/1").status_code == 409


def test_other_customers_cannot_see_my_order(app, customer):
    order_id = place_order(customer).get_json()["id"]
    stranger = app.test_client()
    stranger.post("/register", data={"name": "Stranger", "email": "s@example.com",
                                     "password": "secret-pass", "confirm": "secret-pass"})
    assert stranger.get(f"/orders/{order_id}").status_code == 404
    assert stranger.get(f"/api/orders/{order_id}").status_code == 404


def test_deleting_product_keeps_old_order(customer, admin):
    order_id = place_order(customer).get_json()["id"]
    assert admin.delete("/api/products/1").status_code == 204
    line = customer.get(f"/api/orders/{order_id}").get_json()["items"][0]
    assert line["name"] == "Orchard Dreadnought" and line["product_id"] is None


def test_review_only_after_delivery(customer, admin):
    review = {"rating": 5, "comment": "<script>alert(1)</script>"}
    address = "/api/products/1/reviews"
    assert customer.post(address, json=review).status_code == 403  # not bought
    order_id = place_order(customer).get_json()["id"]
    assert customer.post(address, json=review).status_code == 403  # not delivered yet
    deliver(admin, customer, order_id)
    assert customer.post(address, json=review).status_code == 201
    assert customer.post(address, json=review).status_code == 409  # only one each
    page = customer.get("/product/1").data
    assert b"<script>alert" not in page and b"&lt;script&gt;" in page


def test_photo_upload(admin):
    picture = BytesIO()
    Image.new("RGB", (1500, 1000), "red").save(picture, "PNG")
    form = {**NEW_PRODUCT, "brand_id": 0, "new_brand": "Yamaha"}
    good = {**form, "photo": (BytesIO(picture.getvalue()), "guitar.png")}
    assert admin.post("/admin/products/new", data=good).status_code == 302
    product = admin.get("/api/products?q=Ukulele").get_json()[0]
    assert product["brand"] == "Yamaha"
    sent = admin.get(product["image_url"])
    assert sent.mimetype == "image/jpeg" and Image.open(BytesIO(sent.data)).size == (900, 900)
    fake = {**form, "photo": (BytesIO(b"<script>not a picture</script>"), "x.png")}
    assert b"not a picture" in admin.post("/admin/products/new", data=fake).data
    assert len(admin.get("/api/products?q=Ukulele").get_json()) == 1
    assert admin.delete(f"/api/products/{product['id']}").status_code == 204


def test_editing_a_product_that_already_has_a_photo(admin):
    picture = BytesIO()
    Image.new("RGB", (800, 600), "blue").save(picture, "PNG")
    admin.post("/admin/products/1/edit", data={**NEW_PRODUCT, "photo": (picture, "a.png")})
    before = admin.get("/api/products/1").get_json()["image_url"]
    # change only the name, choose no new file: this used to crash
    response = admin.post("/admin/products/1/edit", data={**NEW_PRODUCT, "name": "Renamed"})
    assert response.status_code == 302
    after = admin.get("/api/products/1").get_json()
    assert after["name"] == "Renamed" and after["image_url"] == before  # photo kept
    assert admin.get("/admin/products/1/edit").status_code == 200


def test_new_brand_name_required_when_chosen(admin):
    page = admin.post("/admin/products/new", data={**NEW_PRODUCT, "brand_id": 0})
    assert b"Type the name of the new brand" in page.data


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


def test_every_page_renders_when_logged_in(customer, admin):
    customer.post("/api/cart/1")
    for address in ("/cart", "/checkout"):
        assert customer.get(address).status_code == 200, address
    response = customer.post("/checkout", data=DELIVERY)
    assert response.status_code == 302
    for address in ("/profile", response.headers["Location"], "/orders/1/edit"):
        assert customer.get(address).status_code == 200, address
    for address in ("/admin/", "/admin/products/new", "/admin/products/1/edit",
                    "/admin/orders/1", "/product/1"):
        assert admin.get(address).status_code == 200, address


def test_csrf_blocks_forged_requests(app, customer):
    app.config["WTF_CSRF_ENABLED"] = True
    assert customer.post("/api/cart/1").status_code == 400
    assert customer.post("/logout").status_code == 400
    token = customer.get("/api/csrf-token").get_json()["csrf_token"]
    assert customer.post("/api/cart/1", headers={"X-CSRFToken": token}).status_code == 201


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
