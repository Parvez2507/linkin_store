# LINKIN STORE: API documentation

The API is REST: each address is a **resource** (products, cart, orders) and the HTTP **method** says what to do with it.
All replies are JSON. The website's own JavaScript uses the same API (for example "Add to cart").

| Method | Meaning | Safe to repeat? |
|---|---|---|
| GET | read | yes |
| POST | create | no |
| PUT | replace a whole thing | yes |
| PATCH | change part of a thing | usually |
| DELETE | remove | yes |

## How to call it (Postman or curl)
1. **Get a CSRF token** (a one-time-looking code that proves a request comes from a real session):
   `GET /api/csrf-token` returns `{"csrf_token": "..."}`.
2. **Log in:** `POST /api/login` with header `X-CSRFToken: <token>` and body
   `{"email": "demo@linkin.example", "password": "..."}`. The reply contains a **new** token.
   Postman keeps the session cookie for you.
3. **Every POST, PUT, PATCH and DELETE** must carry the header `X-CSRFToken` with the newest token. GET requests do not need it.
4. On the live HTTPS site, also send a `Referer` header with the site's address.

## Status codes
| Code | Meaning |
|---|---|
| 200 OK / 201 Created / 204 No content | worked (204 = deleted, empty body) |
| 400 Bad request | invalid data. The reply lists which fields. |
| 401 Unauthorized | not logged in, or wrong password |
| 403 Forbidden | logged in but not allowed (e.g. a customer using a staff action) |
| 404 Not found | does not exist, or belongs to someone else |
| 409 Conflict | clashes with the current state (not enough stock or money, wrong order step, duplicate review) |
| 429 Too many requests | 5 wrong passwords: wait 15 minutes |

Error body: `{"error": "text"}`. Validation errors: `{"error": "Validation failed.", "fields": {"phone": ["..."]}}`.

## Endpoints
**Who:** 🌐 anyone · 👤 logged-in customer or staff · 🛠 staff only

### Account
| Method and address | Who | Body | Reply |
|---|---|---|---|
| GET /api/csrf-token | 🌐 | | `{"csrf_token"}` |
| POST /api/login | 🌐 | `email`, `password` | `200` `{"name", "is_admin", "csrf_token"}`; `401`; `429` |
| GET /api/wallet | 👤 | | `{"card_number", "balance", "payments": [...]}` |

### Catalogue
| Method and address | Who | Notes |
|---|---|---|
| GET /api/categories | 🌐 | list of `{id, name, slug}` |
| GET /api/products | 🌐 | optional query: `q` (search text), `category` (slug), `brand` (id), `min_price`, `max_price` |
| GET /api/products/{id} | 🌐 | one product, `404` if missing |
| POST /api/products | 🛠 | create. Body: `name`, `description`, `price`, `stock`, `image`, `category_id`, `brand_id` (use `0` plus `new_brand` for a new brand). `201` |
| PUT /api/products/{id} | 🛠 | replace. Same body. `200` |
| DELETE /api/products/{id} | 🛠 | `204`. Old orders keep their record. |

Product object:
```json
{"id": 10, "name": "Brass Ring Snare", "description": "A 14-inch snare...", "price": 1600000,
 "stock": 5, "brand": "Registan", "brand_id": 2, "category": "Drums", "category_id": 3,
 "image": "snare.svg", "image_url": "/static/img/snare.svg"}
```
Search example: `GET /api/products?category=drums&max_price=2000000` returns the two drum products under 2 000 000 so'm.

### Reviews
| Method and address | Who | Notes |
|---|---|---|
| GET /api/products/{id}/reviews | 🌐 | list |
| POST /api/products/{id}/reviews | 👤 | body `rating` (1–5), `comment` (5–600). `403` unless the customer's order containing this product is delivered; `409` if already reviewed. |

### Cart
| Method and address | Who | Notes |
|---|---|---|
| GET /api/cart | 👤 | `{"items": [...], "count", "total"}` |
| POST /api/cart/{product_id} | 👤 | adds 1. `201`. `409` if over stock. Staff get `409`. |
| PATCH /api/cart/{product_id} | 👤 | body `{"quantity": 3}` (1–99) |
| DELETE /api/cart/{product_id} | 👤 | removes the line |

```json
POST /api/cart/1  ->  201
{"count": 1, "total": 3200000,
 "items": [{"product_id": 1, "name": "Orchard Dreadnought", "quantity": 1, "line_total": 3200000}]}

PATCH /api/cart/1  {"quantity": 99}  ->  409
{"error": "Only 6 of Orchard Dreadnought in stock."}
```

### Orders
| Method and address | Who | Notes |
|---|---|---|
| GET /api/orders | 👤 | customers: their own; staff: all |
| POST /api/orders | 👤 | **pays and creates the order from the cart.** Body: `full_name`, `phone`, `city`, `address`, `card_number`. `201`. |
| GET /api/orders/{id} | 👤 | owner or staff; others get `404` |
| PATCH /api/orders/{id} | 👤 | body `{"status": "..."}`: see the rules below |
| DELETE /api/orders/{id} | 🛠 | only cancelled orders (`409` otherwise) |

**Who may change the status**

| From | Staff may set | Customer may set |
|---|---|---|
| placed | accepted, cancelled | cancelled |
| accepted | shipped, cancelled | nothing |
| shipped | cancelled | **delivered** (confirms receipt) |
| delivered, cancelled | nothing | nothing |

Cancelling returns the goods to stock and the money to the customer. Anything else gives `409`.

```json
POST /api/orders  ->  201
{"id": 1, "status": "placed", "status_label": "Waiting for the shop", "total": 3200000,
 "full_name": "Demo Customer", "phone": "+998 90 123 45 67", "city": "Tashkent",
 "address": "1 Example Street", "created_at": "2026-12-09T06:04:02+00:00",
 "items": [{"product_id": 1, "name": "Orchard Dreadnought", "unit_price": 3200000, "quantity": 1}],
 "history": [{"status": "placed", "at": "2026-12-09T06:04:02+00:00"}]}

POST /api/orders  (phone "abc")  ->  400
{"error": "Validation failed.",
 "fields": {"phone": ["Field must be between 7 and 20 characters long.", "Use digits only."]}}
```
Wallet after that order: `{"card_number": "0000 1111 2222 3333", "balance": 26800000, "payments": [{"id": 1, "order_id": 1, "kind": "payment", "amount": 3200000, "created_at": "..."}]}`

### Other
`GET /health` returns `{"status": "ok"}` when the site and database work (used by the host).
