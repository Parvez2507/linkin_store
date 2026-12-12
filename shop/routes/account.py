"""Pages for a logged-in customer."""
from flask import Blueprint, render_template

from ..auth_helpers import login_required


bp = Blueprint("account", __name__)


@bp.get("/profile")
@login_required
def profile():
    """Day 3: only a skeleton. Orders and the card arrive on day 4."""
    return render_template("account/profile.html")
