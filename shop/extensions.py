"""Shared tools, created here so every file can import them without loops."""
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect

db = SQLAlchemy()     # talks to PostgreSQL
csrf = CSRFProtect()  # rejects forged form submissions
