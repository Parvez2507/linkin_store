# Middleware: what it is and how we use it

**Plain explanation.** A web request travels: browser → server → your page function → back to the browser.
**Middleware is code placed on that road that handles every request, before or after the page function.**
Like a building's entrance: a guard checks everyone in and stamps everyone out, so the offices (page functions) do not repeat that work.

Without middleware we would copy "check who is logged in" and "add safety headers" into dozens of functions.

## Our middleware (in order)
| Order | Name | File | Runs | What it does |
|---|---|---|---|---|
| 1 | `ProxyFix` | `middleware.py` | before | Render sits in front of our app. It tells us the real address and that the visitor used HTTPS. Without it, secure cookies would break. |
| 2 | `start_timer` | `middleware.py` | before | Notes the start time. |
| 3 | `load_current_user` | `auth_helpers.py` | before | Reads the session cookie and finds the user, so every page knows `g.user`. |
| 4 | *the page function* | `routes/` | | Does the real job. |
| 5 | `add_security_headers` | `middleware.py` | after | Adds Content-Security-Policy, nosniff, Referrer-Policy (and HSTS on the live site). |
| 6 | `log_request` | `middleware.py` | after | Writes one line: method, address, status, milliseconds, user id. No passwords or form data. |
| – | CSRF protection | `extensions.py` | before | Flask-WTF rejects POST requests without a valid token. |
| – | Error handlers | `__init__.py` | on error | Turn exceptions into a friendly page or JSON. |

**Decorators** (`@login_required`, `@admin_required` in `auth_helpers.py`) are *per-route* guards: the same idea, but only for the pages that carry them. They return `401`/redirect for visitors and `403` for non-staff.

Flask hooks used: `before_request`, `after_request`, `errorhandler`, and `wsgi_app` wrapping (for `ProxyFix`).

## Viva answer
"Middleware is code that runs on every request before or after the view. In my project it identifies the user, adds security headers, logs the request, and fixes proxy details. That keeps the views short and the rules in one place."

## Try it
Run the site and watch the terminal: each click prints a line such as `GET /shop -> 200 in 12 ms (user -)`.
