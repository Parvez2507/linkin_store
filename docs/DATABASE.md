# Database (PostgreSQL, 12 tables)

```mermaid
erDiagram
    users ||--|| cards : has
    users ||--o{ orders : places
    users ||--o{ cart_items : "keeps in cart"
    users ||--o{ reviews : writes
    categories ||--o{ products : groups
    brands ||--o{ products : makes
    products ||--o| product_images : "may have"
    products ||--o{ cart_items : "is in"
    products ||--o{ reviews : receives
    products |o--o{ order_items : "sold as"
    orders ||--|{ order_items : contains
    orders ||--|{ order_events : "history of"
    orders |o--o{ payments : "paid by"
    cards ||--o{ payments : "sends or receives"
```

| Table | Holds | Linked to |
|---|---|---|
| users | name, email, password hash, is_admin | |
| cards | demo number and balance | users (one each) |
| categories | Guitars, Keyboards... | |
| brands | maker names | |
| products | name, description, price, stock | categories, brands |
| product_images | uploaded photo | products |
| cart_items | what is in a cart, quantity | users, products |
| orders | delivery details and status | users |
| order_items | what was bought, price then | orders, products |
| order_events | each status and its time | orders |
| payments | money moved: payment or refund | orders, cards (from, to) |
| reviews | rating and comment | users, products |

**Relationships in words**
- One to one: a user has one card; a product has at most one photo.
- One to many: one user has many orders; one category has many products.
- Many to many: orders and products, joined through `order_items`.

**What happens to money and stock**
| Event | Stock | Money |
|---|---|---|
| Customer pays | goes down (reserved) | customer to shop |
| Accepted, on the way, delivered (customer confirms) | no change | no change |
| Cancelled | goes back | shop refunds customer |

**Normalisation:** each fact is stored once and referred to by id. `order_items` copies name and
price on purpose, because a receipt must not change. `cards.balance` is stored for speed and
locking; `payments` is its history.
