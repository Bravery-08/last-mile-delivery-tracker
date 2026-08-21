# Delivery Management System — Phase 3

Schema, migrations, JWT auth, and role guards (phase 1); admin CRUD for zones,
zone-areas, rate cards, and COD config (phase 2); and now the order-creation flow --
the rate engine, `/orders/quote`, and `/orders` confirm (phase 3).

## Setup

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# edit .env: set DATABASE_URL to your own Postgres instance, and generate a real
# JWT_SECRET_KEY with:
python3 -c "import secrets; print(secrets.token_hex(32))"
```

You need a real Postgres database (local via Docker, or a free Neon/Supabase instance) —
this schema relies on native Postgres `ENUM` types, so SQLite won't fully represent it
(SQLite is fine for the pytest suite, see below, but not for the real migration).

## Run the migration

```bash
export FLASK_APP=wsgi.py   # or `set` on Windows
flask db upgrade
```

This applies the existing migration in `migrations/versions/` and creates all 10 tables
plus 8 Postgres enum types. `flask db upgrade` was verified to run clean on a fresh
database — no manual fixes needed.

## Create the first admin

```bash
flask seed-admin --name "Your Name" --email "admin@example.com" --password "yourpassword"
```

Safe to re-run — it skips if an admin already exists rather than creating a duplicate.

## Run the app

```bash
flask run
```

## Run the tests

```bash
pytest tests/ -v
```

Uses SQLite in-memory by default (fast, and behaviorally identical to Postgres for
this test suite — verified by running the same 8 tests against both). To run against
Postgres instead:

```bash
TEST_DATABASE_URL="postgresql://user:pass@localhost:5432/your_test_db" pytest tests/ -v
```

## Pricing setup (needed before quote/confirm will work)

```bash
flask seed-pricing
```

Creates the 4 rate-card rows (`B2B`/`B2C` x `intra`/`inter`) and 2 COD-config rows with
zeroed placeholders -- safe to re-run, skips rows that already exist. An admin then sets
real values via `PUT /api/admin/rate-cards/<id>` and `PUT /api/admin/cod-surcharge/<order_type>`.
Until that's done, `/orders/quote` and `/orders` will return a `500` for any
`order_type`/zone-relation combination that hasn't been priced yet -- that's deliberate,
not a bug (see `app/orders/pricing.py`).

You also need at least one zone with mapped area codes
(`POST /api/admin/zones`, then `POST /api/admin/zones/<id>/areas`) -- `pickup_area_code`/
`drop_area_code` on a quote or order must resolve to a zone, or the request gets a `422`.

## Orders (phase 3)

| Method | Path | Role | Persists? |
|---|---|---|---|
| POST | `/api/orders/quote` | customer, admin | No -- price preview only |
| POST | `/api/orders` | customer | Yes -- server recomputes the price, never trusts a client-sent one |
| GET | `/api/orders` | customer | -- lists the caller's own orders |
| GET | `/api/orders/<id>` | customer | -- caller's own order only, 404 otherwise |
| POST | `/api/admin/orders` | admin | Yes -- creates an order for a given `customer_id`, same pricing engine |
| GET | `/api/admin/orders` | admin | -- all orders, optionally filtered by `?status=`, `?zone_id=`, `?agent_id=` |

```bash
curl -X POST localhost:5000/api/orders/quote -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "order_type": "B2C", "payment_type": "cod",
    "pickup_address": "12 Anna Salai, Chennai", "pickup_area_code": "600001",
    "drop_address": "45 Gandhi Rd, Chennai", "drop_area_code": "600002",
    "length_cm": 30, "breadth_cm": 20, "height_cm": 15, "actual_weight_kg": 2
  }'

# Same body to /api/orders (no trailing "/quote") persists it once you're happy with the price.
```

`assigned_agent_id` is always `null` on a freshly confirmed order -- auto-assignment is
phase 4. No `order_status_history` row gets written at creation either -- that's phase 5.

### Admin-on-behalf-of-customer

```bash
curl -X POST localhost:5000/api/admin/orders -H "Authorization: Bearer <admin token>" \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": 7,
    "order_type": "B2C", "payment_type": "cod",
    "pickup_address": "12 Anna Salai, Chennai", "pickup_area_code": "600001",
    "drop_address": "45 Gandhi Rd, Chennai", "drop_area_code": "600002",
    "length_cm": 30, "breadth_cm": 20, "height_cm": 15, "actual_weight_kg": 2
  }'
```

`customer_id` must belong to an existing user with `role=customer` -- pointing it at an
agent, another admin, or a nonexistent id all get a `422`. Everything else works exactly
like the customer's own `POST /api/orders`: same validation, same `price_order()`, same
rejection of a client-sent price (there isn't one to send here in the first place, since
`customer_id` is the only extra field). `created_by` is set to the admin's own id, so
`GET /api/admin/orders` and `Order.to_dict()` always show who actually placed each order
versus who it's for.

```bash
curl "localhost:5000/api/admin/orders?status=created&zone_id=3" -H "Authorization: Bearer <admin token>"
```

All three filters are optional and combinable. `status` must be one of the six values in
`OrderStatusEnum`; `zone_id` matches an order whose *pickup or drop* zone is that id;
`agent_id` matches `assigned_agent_id`. Since every order is `status=created` with no
agent until phases 4/5 exist, `status`/`agent_id` filtering has nothing to differentiate
yet -- the filters are still real and tested, there's just one value on offer for now.

## Quick manual check

```bash
# register
curl -X POST localhost:5000/api/auth/register -H "Content-Type: application/json" \
  -d '{"name":"Test","email":"test@example.com","password":"password123"}'

# login
curl -X POST localhost:5000/api/auth/login -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password123"}'

# /me (paste the access_token from login)
curl localhost:5000/api/auth/me -H "Authorization: Bearer <token>"
```

## What's here vs. what's next

Phases 1-3 are done: schema, migrations, auth, role guards; zone/rate-card/COD-config
admin CRUD; and order creation (rate engine, quote, confirm). Auto-assignment, status
transitions + immutable history, failed-delivery/reschedule, notifications, and the
frontend are all later phases -- the tables for everything already exist, but the
business logic on top of them doesn't yet.
