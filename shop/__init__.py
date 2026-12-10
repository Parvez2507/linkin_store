"""The "application factory": builds the Flask app and plugs all the parts in."""
from flask import Flask, render_template
from werkzeug.exceptions import HTTPException

from .config import load_config


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(test_config or load_config())

    from .routes import store

    app.register_blueprint(store.bp)

    @app.template_filter("som")
    def som(amount):
        """4500000 becomes '4 500 000 so'm'."""
        return f"{amount:,} so'm".replace(",", " ").replace(" ", "\u00a0")  # never wraps

    @app.errorhandler(HTTPException)
    def http_error(error):
        return render_template("error.html", code=error.code, message=error.description), error.code

    return app
