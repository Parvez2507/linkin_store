"""Register, log in, log out."""
from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..auth_helpers import log_in
from ..extensions import db
from ..forms import LoginForm, RegisterForm
from ..middleware import clear_failures, record_failure, too_many_failures
from ..models import User
from ..services import create_card

bp = Blueprint("auth", __name__)


def find_user(email):
    return db.session.scalar(select(User).where(User.email == email.lower()))


def safe_next_page():
    """Only redirect to pages on OUR site, never to another website."""
    target = request.args.get("next", "")
    if target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return url_for("store.home")


@bp.route("/register", methods=["GET", "POST"])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(name=form.name.data, email=form.email.data.lower())
        user.set_password(form.password.data)
        create_card(user)  # demo money to shop with
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:  # the database says this email already exists
            db.session.rollback()
            form.email.errors.append("An account with this email already exists.")
        else:
            log_in(user)
            flash("Welcome to LINKIN STORE!", "success")
            return redirect(url_for("store.home"))
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        if too_many_failures(current_app, form.email.data):
            flash("Too many wrong attempts. Please wait 15 minutes and try again.", "error")
            return render_template("auth/login.html", form=form), 429
        user = find_user(form.email.data)
        if user and user.check_password(form.password.data):
            clear_failures(current_app, form.email.data)
            log_in(user)
            flash(f"Good to see you, {user.name}.", "success")
            if user.is_admin and not request.args.get("next"):
                return redirect(url_for("admin.dashboard"))
            return redirect(safe_next_page())
        # Same message for both cases, so nobody can discover which emails exist
        record_failure(current_app, form.email.data)
        flash("Wrong email or password.", "error")
    return render_template("auth/login.html", form=form)


@bp.post("/logout")
def logout():
    session.clear()
    flash("You are logged out. Your cart is saved.", "info")
    return redirect(url_for("store.home"))
