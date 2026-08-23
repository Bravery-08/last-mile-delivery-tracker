# Last-Mile Delivery Tracker

A role-based delivery management platform: customers and admins create orders
with an admin-configurable, server-computed charge; orders get auto-assigned
to an available delivery agent by zone; every status change is logged to an
immutable history and triggers an email + SMS; a failed delivery can be
rescheduled, which re-runs assignment for the new attempt.

All 9 phases are complete. This file covers the whole system end to end and
is the one to start with; `backend/README.md` and `frontend/README.md` go
much deeper on their own side (full API reference with `curl` examples,
design notes on every phase, known limitations) and are linked from the
relevant sections below rather than repeated here.

## Live app

- Frontend: `<fill in your Vercel URL>`
- API: `<fill in your Render/Railway URL>`
- Test accounts (seeded — see "Deploying" below):
  - Admin: `<email>` / `<password>`
  - Customer: `<email>` / `<password>`
  - Agent: `<email>` / `<password>`

## Tech stack

Flask · SQLAlchemy · Celery · Redis · PostgreSQL · JWT auth — Vue 3 · Vite · Pinia

## Architecture

```
Vercel (Vue 3 build)
        |  REST calls, JWT bearer auth
        v
Web service (Flask + gunicorn)  ---writes--->  Postgres
        |  enqueues
        v
     Redis  <---dequeues---  Worker service (Celery)
                                    |
                                    v
                          Email + SMS providers
```

The web and worker services both run the same Flask app factory
(`backend/app/__init__.py`) but for different reasons: the web service
answers HTTP requests, the worker only exists to run `notify` (queued by
every status change) against Postgres and the two notification-provider
APIs. Deploying only the web service is the single most common way this
half-works silently — see "Deploying" below.

## Database schema

10 tables, matching `backend/app/models/`. FKs shown as `→`; `PK/FK` means
the column is both.

```
users
  id PK, name, email UNIQUE, password_hash, role ENUM(customer,agent,admin), phone, created_at

agent_profiles                    -- 1:1 with users where role=agent
  user_id PK/FK→users, zone_id FK→zones NULL, current_lat, current_lng,
  is_available BOOL, last_assigned_at, last_location_update
  INDEX (zone_id, is_available)   -- auto_assign()'s hot path, see below

zones
  id PK, name UNIQUE, created_at

zone_areas                        -- admin maps pincodes/localities to a zone
  id PK, zone_id FK→zones, area_code UNIQUE

rate_cards
  id PK, order_type ENUM(B2B,B2C), zone_relation ENUM(intra,inter),
  base_charge NUMERIC(10,2), rate_per_kg NUMERIC(10,2), updated_at
  UNIQUE(order_type, zone_relation)   -- 4 rows total, admin-editable

cod_surcharge_config
  order_type PK ENUM(B2B,B2C), surcharge_type ENUM(flat,percentage), value NUMERIC(10,2)

orders
  id PK, customer_id FK→users, created_by FK→users,
  order_type, payment_type,
  pickup_address, pickup_area_code, pickup_zone_id FK→zones,
  drop_address, drop_area_code, drop_zone_id FK→zones,
  length_cm, breadth_cm, height_cm, actual_weight_kg, volumetric_weight_kg, billed_weight_kg,
  base_charge, cod_surcharge, total_charge  (all NUMERIC(10,2)),
  status ENUM(created,picked_up,in_transit,out_for_delivery,delivered,failed),  -- denormalized,
                                                                                 -- kept in sync with
                                                                                 -- history in one write path
  assigned_agent_id FK→users NULL, scheduled_delivery_date, created_at, updated_at

order_status_history               -- append-only: no code path ever calls
  id PK, order_id FK→orders,        -- .update()/.delete() on this table
  status, changed_by_user_id FK→users, changed_by_role, note, created_at

reschedule_requests
  id PK, order_id FK→orders, failed_history_id FK→order_status_history,
  requested_new_date, new_agent_id FK→users NULL, created_at

notifications                      -- audit log of every send attempt, success or failure
  id PK, order_id FK→orders, channel ENUM(email,sms), recipient, template,
  status ENUM(sent,failed), created_at
```

All ten `ENUM` types are native Postgres enums (see `migrations/versions/`),
which is why the app needs real Postgres and not SQLite outside the test
suite — `backend/README.md`'s "Setup" section covers this.

## Rate calculation engine

`backend/app/orders/pricing.py:price_order()` — the one place a price is
computed, called by both `/orders/quote` (preview) and `/orders` (confirm),
so the two can never drift apart and a client-sent price is never even read:

1. Resolve `pickup_area_code`/`drop_area_code` against `zone_areas` → 422 if
   either isn't mapped to a zone.
2. `volumetric_weight = (L × B × H) / 5000`; `billed_weight = max(actual, volumetric)`.
3. `zone_relation` = `intra` if pickup and drop resolve to the same zone, else `inter`.
4. Look up the matching `rate_cards` row for `(order_type, zone_relation)` →
   `base_charge = rate.base_charge + billed_weight × rate.rate_per_kg`.
5. If `payment_type == cod`, add the `order_type`'s `cod_surcharge_config`
   (flat amount, or a percentage of `base_charge`).
6. All currency math happens in `Decimal`, not `float` — `billed_weight` is
   routed through `str()` before promotion to `Decimal` specifically to avoid
   binary float representation noise (`Decimal(2.675) != Decimal("2.675")`).

`POST /orders` recomputes this from scratch server-side rather than trusting
whatever the `/quote` call returned — there's no price field a client can
send that this function would ever read.

## Auto-assignment logic

`backend/app/orders/assignment.py:auto_assign()` — runs automatically on
every order confirmation, and on demand via
`POST /admin/orders/<id>/auto-assign`:

1. Filter `agent_profiles` to `zone_id = order.pickup_zone_id AND is_available = true`.
2. Pick the one with the oldest `last_assigned_at` (`NULLS FIRST`, `user_id`
   as a deterministic tiebreak for agents never yet assigned) — round robin.
3. No candidate → `assigned_agent_id` stays `null`, not an error; an admin
   retries later.

Distance-based ranking was deliberately left out: the brief's "current
location **or** zone" is explicit permission to skip geocoding, and there's
no `pickup_lat`/`pickup_lng` anywhere in the schema. On Postgres, the
candidate query takes `FOR UPDATE SKIP LOCKED` so two orders confirmed in
the same zone at nearly the same instant can't both land on the same agent.

## Order status lifecycle

```
created -> picked_up -> in_transit -> out_for_delivery -> delivered   (terminal)
                                            |
                                          failed   (terminal for this attempt --
                                                     re-entry to picked_up is the
                                                     reschedule flow, below)
```

Every write goes through `log_status_change()`
(`backend/app/orders/status.py`), which updates the denormalized
`orders.status`, inserts the append-only `order_status_history` row, and
queues the notification, all in one place. Admin override
(`PATCH /admin/orders/<id>/override-status`) can force any status regardless
of the diagram above; the history row is written with
`changed_by_role='admin'` and the note prefixed `[ADMIN OVERRIDE]`, so the
audit trail still shows it wasn't a normal transition.

## Failed delivery & reschedule

A `failed` order has no agent-legal transition out of it. Three paths, all
converging on the same re-entry — back to `picked_up`, not `created`, since
the package never left the pipeline:

- **Customer reschedules** (`POST /orders/<id>/reschedule`) — records a
  `reschedule_requests` row against the most recent `failed` history entry,
  updates `scheduled_delivery_date`, then re-runs `auto_assign()`. If nobody's
  free, the request is still saved and `orders.status` deliberately stays
  `failed` rather than falsely claiming an agent has the package.
- **Admin manually assigns** or **retries auto-assign** on a `failed` order —
  both close out an open reschedule request the same way, or work without
  one ever having been filed.

Every attempt is fully audited via `order_status_history` and
`reschedule_requests` regardless of how many times an order fails — full
detail in `backend/README.md`'s "Failed delivery & reschedule" section.

## Deploying

Order: Postgres → backend (web + worker) → seed data → frontend.

1. **Database** — create a Supabase or Neon project, grab the connection
   string. Run the migration once against it:
   ```bash
   cd backend
   DATABASE_URL="<your remote connection string>" FLASK_APP=wsgi.py flask db upgrade
   ```
   Use the *direct* connection string (port 5432) for this, not a pooled one
   (Supabase's pgbouncer, port 6543) — migrations don't play well through a
   pooler. The app's normal runtime traffic can use either.

2. **Backend — web + worker, one Redis** — `render.yaml` (repo root) defines
   both services plus a managed Redis in one Blueprint: in the Render
   dashboard, **New > Blueprint**, point it at this repo. That alone is what
   makes the worker impossible to forget — see the file's own header comment
   for why it's set up this way, and for the note on `sync: false` vars you
   still need to fill in by hand (`DATABASE_URL`, `FRONTEND_URL`, provider
   API keys). On Railway, or if you'd rather not use a Blueprint, add the web
   and worker as two separate services pointed at the same repo/root
   directory (`backend`), using `backend/Procfile`'s two process types as the
   start commands, both wired to the same `REDIS_URL`.

3. **Seed data:**
   ```bash
   flask seed-admin --name "Your Name" --email admin@example.com --password ...
   flask seed-pricing
   ```
   Then log in as that admin and create at least one zone with mapped area
   codes (`POST /admin/zones`, `POST /admin/zones/<id>/areas`) and real rate
   card values (`PUT /admin/rate-cards/<id>`) — `flask seed-pricing` only
   creates zeroed placeholder rows. Add a customer and an agent account too
   (`POST /admin/users`) so the "Test accounts" section above has something
   real to point at.

4. **Frontend (Vercel)** — import the repo, root directory `frontend`, build
   command `npm run build`, output `dist`. Set `VITE_API_URL` to the backend
   URL from step 2, then set that same backend's `FRONTEND_URL` env var to
   the Vercel domain Vercel gives you, so CORS allows it.

5. **Smoke test**, in order: register a customer → log in as the seeded
   admin → confirm a quote's numbers → confirm the order got an agent
   auto-assigned → update status as that agent → confirm an email/SMS
   actually landed (or, with `NOTIFY_DRY_RUN=true`, confirm a row appeared in
   `notifications`) → check the *worker* service's own logs show the task
   running, not just the web service's.

**Known gotchas:**
- Free-tier web services on Render/Railway spin down after inactivity —
  first request after idle can take 30–50s. That's expected, not a bug, if
  you're hitting a cold instance.
- `JWT_SECRET_KEY` must be the *same* value on both the web and worker
  services (the worker's config loads it too, even though no route in that
  process ever checks it) — `render.yaml`'s comments flag exactly where.
- This repo's `render.yaml` and `backend/Procfile` have been written and
  reviewed against Render's current Blueprint docs, but not synced against a
  live Render account — double-check field names there on first use.

## Documentation

- `backend/README.md` — full setup, migrations, every phase's API reference
  with `curl` examples, notification-provider setup, testing.
- `frontend/README.md` — setup, structure, design notes, known limitations.
- `SYSTEM_DESIGN_DRAFT.md` — a section-by-section outline for the 800-word
  system design write-up the original brief calls for; still needs
  finishing in your own words before it's submission-ready.

## Tests

```bash
cd backend && pytest tests/ -v      # 90+ cases, SQLite in-memory, no Redis needed
cd frontend && npm test             # the two logic-bearing modules, node:test
```
