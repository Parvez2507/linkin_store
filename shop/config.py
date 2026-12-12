"""All settings, read from environment variables (the .env file on your computer)."""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()  # copies the lines in .env into the environment


def database_url(raw_url):
    """Tell SQLAlchemy to use the psycopg (version 3) driver."""
    for prefix in ("postgres://", "postgresql://"):
        if raw_url.startswith(prefix):
            return "postgresql+psycopg://" + raw_url[len(prefix):]
    return raw_url


def load_config():
    """Build the settings dictionary. Stops early if a secret is missing."""
    secret_key = os.environ.get("SECRET_KEY")
    db_url = os.environ.get("DATABASE_URL")
    if not secret_key or not db_url:
        raise RuntimeError("SECRET_KEY and DATABASE_URL must be set. See .env.example.")

    return {
        "SECRET_KEY": secret_key,
        "SQLALCHEMY_DATABASE_URI": database_url(db_url),
        # Check a database connection still works before using it
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True},
        # Cookie safety: JavaScript cannot read it, other sites cannot send it with POSTs
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        # Only send the cookie over HTTPS on the live site
        "SESSION_COOKIE_SECURE": os.environ.get("PRODUCTION") == "1",
        "PERMANENT_SESSION_LIFETIME": timedelta(days=7),
    }
