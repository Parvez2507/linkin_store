"""Shared set-up for the tests. They run on a separate database that is erased each time."""
import os

import pytest

from shop import create_app
from shop.config import database_url
from shop.extensions import db
from shop.seed import ensure_database_exists, seed_data


@pytest.fixture
def app():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL in .env to run the tests.")
    if url == os.environ.get("DATABASE_URL"):
        pytest.exit("TEST_DATABASE_URL must differ from DATABASE_URL: tests erase it.")

    os.environ["SEED_ADMIN_PASSWORD"] = "test-admin-pass"
    os.environ["SEED_DEMO_PASSWORD"] = "test-demo-pass"
    ensure_database_exists(database_url(url))
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "only-for-tests",
        "SQLALCHEMY_DATABASE_URI": database_url(url),
        "WTF_CSRF_ENABLED": False,  # one test below switches it back on
    })
    with app.app_context():
        db.drop_all()
        db.create_all()
        seed_data()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


def logged_in(app, email, password):
    client = app.test_client()
    response = client.post("/api/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return client


@pytest.fixture
def visitor(app):
    return app.test_client()


@pytest.fixture
def customer(app):
    return logged_in(app, "demo@linkin.example", "test-demo-pass")


@pytest.fixture
def admin(app):
    return logged_in(app, "admin@linkin.example", "test-admin-pass")
