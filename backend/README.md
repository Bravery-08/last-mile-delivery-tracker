# Delivery Management System — Phase 8 (complete)

Schema, migrations, JWT auth, and role guards (phase 1); admin CRUD for zones,
zone-areas, rate cards, and COD config (phase 2); the order-creation flow --
the rate engine, `/orders/quote`, and `/orders` confirm (phase 3); agent
accounts, zone + round-robin auto-assignment, and manual assignment (phase 4);
the order status lifecycle -- the immutable history log, agent-driven status
updates, and admin override (phase 5); failed-delivery re-entry -- the
customer-driven reschedule flow, and the two admin paths that close it out
when no agent was free at reschedule time (phase 6); real notifications -- a
Celery task, email + SMS via pluggable provider adapters, and every attempt
logged to the `notifications` table (phase 7); and now the Vue 3 frontend
covering all four role surfaces, plus the two backend additions it needed --
a customer picker endpoint and CORS (phase 8).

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

As of phase 7 you also need Redis reachable at `REDIS_URL` (default
`redis://localhost:6379/0`) to run the Celery worker that sends notifications -- see
"Notifications" below. It's not needed to run the test suite (`CELERY_TASK_ALWAYS_EAGER`
sidesteps it there), only for `flask run` + the worker together.

As of phase 8, `.env` also has `FRONTEND_URL` (default `http://localhost:5173`,
Vite's default dev port) -- this is where CORS gets its allowlist from, so the
Vue frontend's origin has to match it or the browser blocks every request
before the API's response is ever read. Comma-separate multiple origins (e.g.
a deployed frontend URL alongside localhost) if you need more than one.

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
| GET | `/api/orders/<id>` | customer, agent, admin | -- own order (customer) / assigned order (agent) / any order (admin), 404 otherwise. Includes `status_history` (phase 5) and `reschedule_requests` (phase 6) |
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

`assigned_agent_id` is set on confirm whenever an available agent exists in the pickup
zone (phase 4 auto-assignment, see below) -- otherwise it's `null` and an admin can
retry it later. As of phase 5, confirming an order also writes the first
`order_status_history` row (`status: "created"`) -- see "Order status lifecycle" below.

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
`agent_id` matches `assigned_agent_id`. `agent_id` has real orders to differentiate as
of phase 4; `status` can now be any of the six lifecycle values as of phase 5, not just
`created`.

## Agent assignment (phase 4)

### Creating and configuring agents

Agent accounts are created the same way any staff account is (phase 1's `POST
/api/admin/users` with `role: "agent"`) -- that endpoint already creates the matching
`agent_profiles` row (`is_available: false`, no zone yet). Phase 4 adds the endpoints
to manage that profile afterward:

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/api/admin/agents` | admin | List agents, filterable by `?zone_id=` / `?is_available=` |
| PATCH | `/api/admin/agents/<id>` | admin | Set/change zone, force availability off |
| GET | `/api/agent/orders` | agent | The caller's own assigned orders (`?status=all` for history) |
| PATCH | `/api/agent/availability` | agent | Toggle the caller's own availability / update lat-lng |

`<id>` in the admin routes is the agent's user id -- `agent_profiles.user_id` is both
its primary key and its FK to `users.id`, so there's no separate agent-id namespace.

```bash
# create an agent (reuses the phase-1 staff-creation endpoint)
curl -X POST localhost:5000/api/admin/users -H "Authorization: Bearer <admin token>" \
  -H "Content-Type: application/json" \
  -d '{"name":"Ravi Kumar","email":"ravi@example.com","password":"password123","role":"agent"}'

# give them a zone -- required before they can receive any assignment
curl -X PATCH localhost:5000/api/admin/agents/<id> -H "Authorization: Bearer <admin token>" \
  -H "Content-Type: application/json" -d '{"zone_id": 1}'

# the agent logs in and comes on duty themselves
curl -X PATCH localhost:5000/api/agent/availability -H "Authorization: Bearer <agent token>" \
  -H "Content-Type: application/json" -d '{"is_available": true}'
```

### Auto-assignment

Both order-creation endpoints (`POST /api/orders` and `POST /api/admin/orders`) now
call `auto_assign()` (`app/orders/assignment.py`) right after the order is created:
it filters `agent_profiles` down to agents in the order's `pickup_zone_id` with
`is_available=true`, and picks whichever has gone longest without an assignment
(`last_assigned_at ASC NULLS FIRST`, with `user_id ASC` as a tiebreak for agents who've
never been assigned, so the pick is deterministic rather than incidental row order).
If nobody qualifies, `assigned_agent_id` just stays `null` -- not an error, since a zone
temporarily having nobody free is a normal operating condition.

Distance-based ranking (the brief's "current location **or** zone") was deliberately
left out of the core path -- the `or` is explicit permission to skip geocoding, and
`pickup_lat`/`pickup_lng` don't exist anywhere in the `orders` schema. Zone + round-robin
alone is fully compliant.

Two more endpoints round this out:

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | `/api/admin/orders/<id>/auto-assign` | admin | Re-run `auto_assign()` -- e.g. for an order that got no agent at confirm time. Also the phase-6 retry path for a `failed` order once someone frees up (see "Failed delivery & reschedule" below) |
| PATCH | `/api/admin/orders/<id>/assign` | admin | Manually pick a specific agent, overriding auto-assign. Same phase-6 behavior for a `failed` order |

```bash
# retry auto-assignment once an agent frees up
curl -X POST localhost:5000/api/admin/orders/<id>/auto-assign -H "Authorization: Bearer <admin token>"

# manually assign to a specific agent regardless of zone/availability
curl -X PATCH localhost:5000/api/admin/orders/<id>/assign -H "Authorization: Bearer <admin token>" \
  -H "Content-Type: application/json" -d '{"agent_id": 5}'
```

Manual assignment doesn't hard-block on the target agent being unavailable or in a
different zone -- that would defeat the point of an override endpoint that exists
specifically for the cases auto-assign can't handle. It validates only that the id
refers to a real agent, and returns non-blocking `warnings` for the unusual cases
instead (`{"order": {...}, "warnings": ["agent is currently marked unavailable"]}`).

Neither auto- nor manual assignment writes an `order_status_history` row -- assignment
isn't a tracked status, the enum is delivery-only (see "Order status lifecycle" below),
and that holds whether the agent was picked automatically or by an admin override.

On Postgres, `auto_assign()`'s candidate query takes `FOR UPDATE SKIP LOCKED` so two
orders confirmed in the same zone at nearly the same instant can't both land on the same
agent; it's gated to only run on the Postgres dialect (`db.engine.dialect.name ==
"postgresql"`) since SQLite -- what the test suite runs on -- doesn't need it and
shouldn't be relied on to support it.

## Order status lifecycle (phase 5)

```
created -> picked_up -> in_transit -> out_for_delivery -> delivered   (terminal)
                                            |
                                          failed   (terminal for this attempt --
                                                     re-entry to picked_up is
                                                     phase 6's reschedule flow,
                                                     see below)
```

| Method | Path | Role | Purpose |
|---|---|---|---|
| PATCH | `/api/agent/orders/<id>/status` | agent, must be assigned | Advance one legal step |
| PATCH | `/api/admin/orders/<id>/override-status` | admin | Force any status, bypassing the state machine |

```bash
# agent moves their own assigned order forward one step at a time
curl -X PATCH localhost:5000/api/agent/orders/<id>/status -H "Authorization: Bearer <agent token>" \
  -H "Content-Type: application/json" -d '{"status": "picked_up"}'

# admin forces a status directly -- note is required, explaining why
curl -X PATCH localhost:5000/api/admin/orders/<id>/override-status -H "Authorization: Bearer <admin token>" \
  -H "Content-Type: application/json" -d '{"status": "delivered", "note": "phone-confirmed by customer"}'
```

Both routes funnel through one write path, `log_status_change()` in `app/orders/status.py`
-- it updates the denormalized `orders.status` and inserts the immutable
`order_status_history` row together, then queues the notification (email + SMS, as of
phase 7 -- see "Notifications" below). That same function also fires once
more, silently, at order confirmation (`POST /api/orders` and `POST /api/admin/orders`)
to write the very first history row (`status: "created"`), so every order's timeline has
a real starting point instead of picking up mid-story at `picked_up`.

The agent endpoint enforces the diagram above via `assert_valid_transition()` --
`ALLOWED_TRANSITIONS` in `app/orders/status.py` -- and separately checks that the caller
is the order's `assigned_agent_id` (403 if not, 409 if the move itself is illegal). Admin
override skips both checks on purpose: no ownership requirement, no legality check, any
status to any status. It does require `note` (the agent endpoint's `note` stays optional,
matching the original brief), and the entry gets written with `changed_by_role='admin'`
and the note prefixed `[ADMIN OVERRIDE]`, so the audit trail reads as an intentional
forced jump rather than a normal step -- there's no separate `is_override` column, this
prefix is the whole mechanism.

`GET /api/orders/<id>` now returns `status_history` (chronological, oldest first) as an
extra key alongside the existing flat order fields, and is visible to three parties
instead of one: the order's own customer, its currently assigned agent, and any admin.
Everyone else still gets a 404, not a 403 -- same information-hiding rule the route
already used pre-phase-5 for other customers.

## Failed delivery & reschedule (phase 6)

An order stuck at `failed` doesn't get moved by the agent themselves -- there's no
agent-legal transition out of it (see `ALLOWED_TRANSITIONS` above). It moves forward
one of three ways, all converging on the same re-entry: back to `picked_up`, since the
package never physically left the pipeline after a failed attempt -- there's no new
pickup event to wait for, so the redelivery resumes from `picked_up` rather than
restarting at `created`.

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | `/api/orders/<id>/reschedule` | customer, must own the order | Records a new date, re-runs `auto_assign()` |
| PATCH | `/api/admin/orders/<id>/assign` | admin | Same manual-assign endpoint from phase 4 -- now `failed`-aware |
| POST | `/api/admin/orders/<id>/auto-assign` | admin | Same retry endpoint from phase 4 -- now `failed`-aware |

```bash
# customer reschedules after a failed delivery
curl -X POST localhost:5000/api/orders/<id>/reschedule -H "Authorization: Bearer <customer token>" \
  -H "Content-Type: application/json" -d '{"requested_new_date": "2026-09-01"}'
```

All three paths share `app/orders/reschedule.py`:

- **`reschedule_order()`** -- the customer's own call. It records a `reschedule_requests`
  row (linked to the *most recent* `failed` history row -- an order can fail more than
  once, and each attempt gets its own row) and updates `orders.scheduled_delivery_date`
  first, committing that on its own, so the customer's request is durable even if
  assignment fails right after. Then it re-runs `auto_assign()` (the same phase-4
  function, unchanged). If that finds someone, `reschedule_requests.new_agent_id` and
  `orders.assigned_agent_id` are both set and `log_status_change()` writes a `picked_up`
  history row with the customer as actor. `requested_new_date` must be a real future
  date (UTC, matching `app/time_utils.today()`) or the request never gets this far --
  `422` before the `409` "not currently failed" check even applies.

- **If nobody's free**, `reschedule_order()` deliberately leaves `orders.status` at
  `failed` rather than logging `picked_up` with `assigned_agent_id` still `null` --
  that would claim someone has the package when nobody does. The reschedule request and
  the new date are still saved; the response says so (`"reassigned": false`,
  `"new_agent_id": null`), and it's now an admin's job to finish it.

- **`reenter_after_manual_or_retried_assignment()`** is the shared tail for that admin
  half: both `manual_assign_order()` (`PATCH /assign`) and `trigger_auto_assign()`
  (`POST /auto-assign`) call it after landing an agent on an order. It's a no-op for
  every status except `failed` -- routine phase-4 assignment of a fresh `created` order
  is completely untouched. For a `failed` order, it logs the same `picked_up` re-entry
  (admin as actor this time) and links the open `reschedule_requests` row (the one with
  `new_agent_id` still `null`) if one exists. It doesn't require one to exist, either --
  an admin can reassign a failed order directly, without the customer ever having called
  `/reschedule` first.

`GET /api/orders/<id>` grows one more key alongside `status_history`:
`reschedule_requests`, oldest first, each with `requested_new_date`, `new_agent_id`
(`null` until someone closes the loop), and `failed_history_id`.

Reschedule attempts aren't capped -- every attempt is fully audited via
`order_status_history` and `reschedule_requests` regardless of how many times a given
order fails, so there was nothing to gain from adding a limit the brief never asked for.

## Notifications (phase 7)

Every call to `log_status_change()` -- agent-driven updates, admin override, order
confirmation, and phase 6's reschedule re-entry -- queues a Celery task that sends the
customer an email and an SMS about the new status, and logs the outcome (success or
failure) as a row in `notifications`. This is the first phase that actually needs
Celery/Redis running; phases 1-6 only ever queued the notification
(`app/orders/status.py`'s `_queue_notification()` was a no-op placeholder until now).

### Running it locally

```bash
redis-server                                     # or: docker run -p 6379:6379 redis
celery -A celery_worker.celery worker --loglevel=info    # second terminal
flask run                                        # third terminal, same as before
```

`celery_worker.py` (repo root) exists purely as a CLI entrypoint -- it calls
`create_app()` for the side effect of configuring Celery's broker/backend URL and
registering the `notify` task, not for the Flask app object itself.

### Providers

Both channels are pluggable via env vars, so swapping providers never touches
`app/notifications/tasks.py`:

| Var | Values | Default |
|---|---|---|
| `EMAIL_PROVIDER` | `brevo`, `smtp` | `brevo` |
| `SMS_PROVIDER` | `fast2sms`, `msg91` | `fast2sms` |

Brevo needs no domain verification to start sending, just a verified sender email in
your dashboard and an API key. Plain SMTP (`smtp`) works with a Gmail account -- turn on
2-Step Verification, then generate a 16-char app password at
`myaccount.google.com/apppasswords`; the regular account password no longer
authenticates over SMTP.

For SMS, Fast2SMS's "Quick" route (the default) sends without DLT registration (India's
mandatory SMS sender/template registration with TRAI) since it routes through an
international carrier -- no signup wait, but it costs more per message than a
DLT-registered route, and messages can go through a manual review step that only runs
during Fast2SMS's own working hours. That's worth knowing about well before a live demo,
not the day of. MSG91 (`SMS_PROVIDER=msg91`) is the DLT-compliant alternative -- it needs
a template ("flow") created in your MSG91 dashboard first, more setup, but no reliance on
anyone's manual review queue.

Set `NOTIFY_DRY_RUN=true` to exercise the whole pipeline -- task fires, template renders,
a `notifications` row gets written -- without calling any real provider API. Useful
before you've signed up for any of the above, or as a fallback if a provider doesn't
cooperate right before you need it to.

### Design notes

- **Both channels fire on every status change**, not a per-status channel matrix --
  keeps the task and the six templates (`app/notifications/templates.py`) uniform. A
  missing email or phone on the customer's account logs that channel as `failed` (with
  an empty `recipient`) rather than skipping it silently or raising.
- **No automatic Celery retry on the task as a whole.** If email succeeds and SMS fails
  (or vice versa), retrying the whole task would re-send the channel that already went
  out -- each channel is caught and logged independently instead. A provider failure
  (bad API response, missing env var, network timeout -- anything) is always caught and
  logged as a `failed` row; it never propagates back into the request that changed the
  order's status.
- **The reschedule *request* itself doesn't get its own template** -- the customer just
  submitted it, so they already know. The two events worth notifying on are still just
  `failed` (something went wrong) and `picked_up` again once an agent starts the new
  attempt, both of which already run through this same path.

### Testing

`TestingConfig` sets `CELERY_TASK_ALWAYS_EAGER` (`app/config.py`), so `notify.delay(...)`
runs synchronously, in-process, the instant it's called -- the test suite needs no real
Redis or worker. `tests/test_notifications.py` monkeypatches the provider getters so
nothing ever hits a real email/SMS API, and asserts against the `notifications` table
directly.

## Frontend (phase 8)

The Vue 3 SPA lives in `../frontend` — see `frontend/README.md` for setup, structure,
and design notes. It's a separate npm project; nothing here changes how the backend
runs on its own. Two things were added on this side specifically so the frontend had
what it needed:

```bash
# customer picker for "create order for customer" -- POST /api/admin/orders takes a
# customer_id, but there was previously no way for the admin UI to look one up
curl "localhost:5000/api/admin/customers?search=asha" -H "Authorization: Bearer <admin token>"
```

- **`GET /api/admin/customers?search=`** (`app/admin/customers.py`) -- matches on name
  or email, case-insensitive, capped at 20 results. It's a type-ahead picker, not a
  directory, so it doesn't paginate; narrow the search instead.
- **CORS** (`flask-cors`, `app/__init__.py`), scoped to `/api/*` and driven by the new
  `FRONTEND_URL` env var (see "Setup" above) rather than a wildcard -- the frontend runs
  on its own origin (Vite dev server, or a separate deployed domain), so every response
  needs the right headers or the browser drops it before the frontend ever sees it.

`GET /api/admin/agents` (phase 4) needed no changes -- the assign modal and the
"filter by agent" control on All Orders reuse it as-is.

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

All 8 phases are done: schema, migrations, auth, role guards; zone/rate-card/COD-config
admin CRUD; order creation (rate engine, quote, confirm); agent accounts, zone +
round-robin auto-assignment, and manual assignment; the status lifecycle -- immutable
history log, agent-driven status updates, and admin override; failed-delivery re-entry
-- customer-driven reschedule plus the two admin paths that close it out when no agent
was free at reschedule time; real notifications -- a Celery task that sends
email + SMS on every status change via pluggable provider adapters, logging every
attempt to the `notifications` table; and now the Vue 3 frontend (`../frontend`)
covering all four role surfaces -- public, customer, agent, and admin -- plus the
customer-picker endpoint and CORS setup it needed on this side.

What's left is packaging, not building: a deployed environment (see `frontend/README.md`
and this file's "Setup" for what each side needs), and the system-design write-up called
for in the original brief.
