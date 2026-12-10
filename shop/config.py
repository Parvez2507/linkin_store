"""All settings, read from environment variables (the .env file on your computer)."""
import os

from dotenv import load_dotenv

load_dotenv()  # copies the lines in .env into the environment


def load_config():
    """Build the settings dictionary. Stops early if a secret is missing."""
    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key:
        raise RuntimeError("SECRET_KEY must be set. See .env.example.")
    return {"SECRET_KEY": secret_key}
