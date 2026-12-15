"""The "application factory": builds the Flask app and plugs all the parts in."""
import logging
from datetime import timedelta, timezone

from flask import Flask, jsonify, render_template, request
from flask_wtf.csrf import CSRFError
from sqlalchemy import func, select, text
from werkzeug.exceptions import HTTPException

from .config import load_config
from .extensions import csrf, db


def create_app(test_config=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    app = Flask(__name__)
    app.config.update(test_config or load_config())
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # refuse uploads over 5 MB


    db.init_app(app)
    csrf.init_app(app)

    from .auth_helpers import load_current_user
    from .middleware import register_middleware
    from .models import STATUS_LABELS, CartItem
    from .routes import account, admin, api, auth, store
    from .seed import register_commands

    for module in (store, auth, account, admin, api):
        app.register_blueprint(module.bp)
    register_commands(app)

    register_middleware(app)
    app.before_request(load_current_user)
    app.jinja_env.globals["STATUS_LABELS"] = STATUS_LABELS

    @app.template_filter("som")
    def som(amount):
        """4500000 becomes '4 500 000 so'm'."""
        return f"{amount:,} so'm".replace(",", " ").replace(" ", "\u00a0")  # never wraps

    @app.template_filter("local")
    def local(moment, pattern="%d %b %Y, %H:%M"):
        """Show times in Tashkent time (UTC+5), wherever the server is."""
        return moment.astimezone(timezone(timedelta(hours=5))).strftime(pattern)

    @app.context_processor
    def cart_badge():
        """Makes the number of items in the cart available on every page."""
        from flask import g
        count = 0
        if g.get("user"):
            count = db.session.scalar(
                select(func.coalesce(func.sum(CartItem.quantity), 0))
                .where(CartItem.user_id == g.user.id)
            )
        return {"cart_count": count}

    @app.get("/health")
    def health():
        """Used by the host (and you) to check the site and database are alive."""
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok")

    def error_response(code, message):
        """JSON for the API, a friendly page for people."""
        if request.path.startswith("/api/"):
            return jsonify(error=message), code
        return render_template("error.html", code=code, message=message), code

    @app.errorhandler(HTTPException)
    def http_error(error):
        return error_response(error.code, error.description)

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return error_response(400, "Your form expired. Go back, refresh the page and try again.")

    return app
