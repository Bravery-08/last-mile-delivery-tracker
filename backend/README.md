# Delivery Management System — Phase 1

Schema (all 10 tables), migrations, JWT auth, and role guards. Fully implemented and
verified end-to-end against Postgres 16 (fresh migration → seed → tests → live HTTP
smoke test, all passing) — see `phase1_implementation_plan.md` for the full write-up
and rationale behind each design choice.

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

This is Phase 1 only: schema, migrations, auth, role guards. Zone/rate-card/COD-config
CRUD logic, the pricing engine, auto-assignment, status transitions, notifications, and
the frontend are all later phases — the tables for everything already exist, but the
business logic on top of them doesn't yet. See `phase1_implementation_plan.md` §12.
