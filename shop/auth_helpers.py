"""Who is logged in, and who is allowed to do what."""
from functools import wraps

from flask import abort, flash, g, redirect, request, session, url_for

from .extensions import db
from .models import User


def load_current_user():
    """Runs before every request: turns the id in the cookie into a user."""
    user_id = session.get("user_id")
    g.user = db.session.get(User, user_id) if user_id else None


def log_in(user):
    session.clear()  # start fresh, so an old session cannot be reused
    session["user_id"] = user.id
    session.permanent = True


def login_required(view):
    """Put @login_required above a page to keep visitors out."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            if request.path.startswith("/api/"):
                abort(401, "Please log in first.")
            flash("Please log in first.", "info")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    """Only shop staff. A normal customer gets '403 Forbidden'."""
    @wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if not g.user.is_admin:
            abort(403, "This area is for shop staff only.")
        return view(*args, **kwargs)
    return wrapper
