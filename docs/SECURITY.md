# Security: what protects passwords and personal data

## What we protect and how
| Data | Protection |
|---|---|
| **Passwords** | Never stored. We store a salted **scrypt hash** (Werkzeug). A hash cannot be reversed; each password has its own random salt, so equal passwords look different. |
| **Login cookie** | Signed with `SECRET_KEY` (cannot be forged), `HttpOnly` (JavaScript cannot read it), `SameSite=Lax` (other sites cannot send it with a form), `Secure` on the live site (HTTPS only), expires in 7 days. The session is reset at login. |
| **Guessing passwords** | At least 8 characters, common passwords refused, **5 wrong tries then 15 minutes' wait**. Same message for "wrong email" and "wrong password". |
| **Database access** | SQLAlchemy sends values separately from SQL: no SQL injection. |
| **Pages** | Jinja escapes everything; JavaScript uses `textContent`; Content-Security-Policy allows only our own scripts. |
| **Forged requests** | CSRF token on every form and API change. |
| **Other people's data** | A customer sees only their own orders (others get 404); staff pages return 403. |
| **Uploads** | Checked as a real image, re-saved as JPEG (drops hidden data), 5 MB limit. |
| **Secrets** | In `.env` / host settings, never in Git. |
| **Network** | HTTPS on Render; HSTS header; sensitive details not written to logs. |

## Personal data we keep
Name, email, phone, delivery address (in `users` and `orders`). The demo card is invented: **never enter a real card.**

## Honest limits (say these in the viva)
- Phone and address are stored as plain text in PostgreSQL. Access depends on the host's database security. Real shops would also encrypt backups.
- The login throttle is kept in memory: it resets when the server restarts and is counted per server process.
- Registering with an existing email reveals that the email exists (a common trade-off for usability).
- No email verification, no password reset, no two-factor login.
- A stolen session cookie works until it expires (logout deletes it from the browser only).
- The 30-day free database on Render is for demonstration, not for real customers.
- No automatic data deletion or "download my data" feature.

## Verdict
Suitable for coursework and a demo: the common web attacks are covered and tested (see `tests/`). It is **not** ready for real customers' money or sensitive data without the improvements above.
