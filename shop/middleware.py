"""Middleware: code that runs on EVERY request, before or after the page's own function.

Think of a building's entrance: a guard checks everyone coming in (before) and
stamps everyone going out (after). The page functions never have to repeat this.

Order of events for one request:
  1. ProxyFix        (fixes the address details the host hides from us)
  2. start_timer     (before_request: remember when we started)
  3. load_current_user (before_request, in auth_helpers.py: who is logged in?)
  4. ... the page function runs ...
  5. add_security_headers (after_request: attach safety rules to the reply)
  6. log_request     (after_request: write one line to the log)
"""
import logging
import time

from flask import g, request
from werkzeug.middleware.proxy_fix import ProxyFix

log = logging.getLogger("linkin")

# ---------- login throttle: slows down password guessing ----------
MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60


def throttle_key(email):
    """One counter per (email, visitor address)."""
    return f"{email.lower()}|{request.remote_addr}"


def _recent(app, key):
    now = time.time()
    attempts = [t for t in app.extensions["failed_logins"].get(key, []) if now - t < WINDOW_SECONDS]
    app.extensions["failed_logins"][key] = attempts
    return attempts


def too_many_failures(app, email):
    return len(_recent(app, throttle_key(email))) >= MAX_FAILURES


def record_failure(app, email):
    _recent(app, throttle_key(email)).append(time.time())


def clear_failures(app, email):
    app.extensions["failed_logins"].pop(throttle_key(email), None)


# ---------- the middleware itself ----------

def register_middleware(app):
    app.extensions["failed_logins"] = {}  # kept in memory: resets when the server restarts

    # 1. The host (Render) talks to us through a front server. ProxyFix reads the headers
    #    it adds, so Flask knows the visitor really used HTTPS and what their address is.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    @app.before_request
    def start_timer():
        g.started = time.perf_counter()

    @app.after_request
    def add_security_headers(response):
        # Only run scripts from our own site: a second defence against XSS
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"  # browser must not guess types
        response.headers["Referrer-Policy"] = "same-origin"
        if app.config.get("SESSION_COOKIE_SECURE"):  # live HTTPS site only
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.after_request
    def log_request(response):
        """One line per request. No passwords, no form data, no query text."""
        if request.path.startswith("/static/") or app.testing:
            return response
        milliseconds = (time.perf_counter() - g.get("started", time.perf_counter())) * 1000
        user = g.user.id if g.get("user") else "-"
        log.info("%s %s -> %s in %.0f ms (user %s)", request.method, request.path,
                 response.status_code, milliseconds, user)
        return response
