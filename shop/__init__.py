"""The "application factory": builds the Flask app and plugs all the parts in."""

from flask import Flask, jsonify, render_template, request
from sqlalchemy import text
from werkzeug.exceptions import HTTPException

from .config import load_config
from .extensions import db


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(test_config or load_config())

    db.init_app(app)

    from .routes import api, store
    from .seed import register_commands

    for module in (store, api):
        app.register_blueprint(module.bp)
    register_commands(app)


    @app.template_filter("som")
    def som(amount):
        """4500000 becomes '4 500 000 so'm'."""
        return f"{amount:,} so'm".replace(",", " ").replace(" ", "\u00a0")  # never wraps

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

    return app
