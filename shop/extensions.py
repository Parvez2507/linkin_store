"""Shared tools, created here so every file can import them without loops."""
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()     # talks to PostgreSQL
