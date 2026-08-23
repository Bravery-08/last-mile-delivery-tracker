# Delivery Tracker — Frontend (Phase 8)

Vue 3 SPA covering all four role surfaces from the implementation plan: public
(login/register), customer (orders + live-quote order creation + reschedule),
agent (assigned orders + status updates + availability), and admin (zones,
rate cards, COD config, all-orders, assign/override, create-order-for-customer).

Stack: Vue 3 (Composition API, `<script setup>`), Vue Router 4, Pinia, Axios,
Vite. Styling is Bootstrap 5 via CDN (see `index.html`) — no build-time CSS
tooling, kept deliberately simple since the evaluation weight sits in the
backend.

## Setup

```bash
cd frontend
npm install
cp .env.example .env
# .env: VITE_API_URL should point at your running Flask API, e.g.
# http://localhost:5000/api
```

## Run

```bash
npm run dev
```

Starts Vite's dev server on `http://localhost:5173` by default — the backend's
`FRONTEND_URL` (see `backend/.env.example`) must match this for CORS to allow
the requests through.

## Build

```bash
npm run build   # outputs to dist/
npm run preview # serve the production build locally
```

## Tests

```bash
npm test
```

Runs on Node's built-in test runner (`node:test`), zero extra dependencies —
works even before `npm install` finishes, since it only exercises two
dependency-free logic modules:

- `src/composables/quoteFields.js` — the live-quote readiness check (which
  fields must be filled before re-quoting fires).
- `src/constants/orderStatus.js` — the agent-side status-transition map,
  checked against the backend's `ALLOWED_TRANSITIONS`.

These are the two places in the frontend with real branching logic; every
other file is either a thin API wrapper or template/markup, so this is
deliberately not full component/DOM test coverage — see "Known limitations"
below.

## Structure

```
src/
  api/            One thin wrapper module per backend blueprint
                  (auth.js, orders.js, agent.js, admin.js), plus client.js
                  (the shared Axios instance: attaches the JWT, logs out on 401)
  stores/auth.js  Pinia store — token + user, both persisted to localStorage
  router/         Route table + role-based navigation guards
  constants/      Shared lookup tables (status labels/colors/transitions)
  composables/    useLiveQuote (debounced quote-on-input), useToast
  components/
    layout/       AppNavbar, AppLayout (shown only once logged in)
    common/       StatusBadge, DataTable, Modal, ToastStack — reused across
                  every role's list/detail/modal views
    orders/       OrderQuoteForm (shared by customer "new order" and admin
                  "create for customer"), OrderStatusTimeline
  views/
    auth/         LoginView, RegisterView
    customer/     MyOrdersView, NewOrderView, OrderDetailView
    agent/        AssignedOrdersView
    admin/        ZonesView, RateCardsView, CodConfigView, AllOrdersView,
                  CreateOrderView
    ForbiddenView.vue, NotFoundView.vue
```

## Backend contract this frontend relies on

Everything under `/api/orders`, `/api/agent`, and most of `/api/admin` was
already built in phases 1–7 — see `backend/README.md`. Phase 8 added two
things on the backend side specifically so the frontend has what it needs:

- **`GET /api/admin/customers?search=`** — backs the customer picker on
  "Create Order for Customer" (`POST /api/admin/orders` takes a `customer_id`
  but there was previously no way to look one up). Matches on name or email,
  capped at 20 results.
- **CORS** (`flask-cors`, scoped to `/api/*`) — the dev server and the API run
  on different origins, so the browser needs the right headers or every
  request gets blocked before the response is ever read. Allowed origin(s)
  come from `FRONTEND_URL` in the backend's `.env`.

`GET /api/admin/agents` already existed (phase 4) and is reused as-is for the
assign modal and the "filter by agent" control on All Orders.

## Design notes / where things live

- **Live quote** (`useLiveQuote` + `OrderQuoteForm.vue`): watches the form,
  debounces 500ms, and only re-quotes once every *pricing* field is filled —
  typing into the free-text address fields never fires a request. The
  response shape (`billed_weight_kg`, `base_charge`, `cod_surcharge`,
  `total_charge`, …) is read directly from `app/orders/routes.py`'s
  `_serialize_quote`. On confirm, the same form payload is POSTed again — the
  quoted numbers are never sent back, since the server recomputes them.
- **Agent status updates**: `constants/orderStatus.js:AGENT_NEXT_STATUS` is a
  literal copy of the backend's `ALLOWED_TRANSITIONS`, so the UI only ever
  offers a move the API will accept. The "failed" reason note only appears
  when `failed` is a legal next step, matching the backend's optional-note
  behavior.
- **Agent availability**: there's no dedicated `GET` for an agent's own
  profile, so `AssignedOrdersView` seeds its toggle by calling
  `PATCH /api/agent/availability` with an **empty body** on mount — the
  backend only touches fields present in the JSON, so this is a safe,
  side-effect-free read (see `api/agent.js`).
- **Order detail sharing**: `OrderDetailView` is reused for both the
  customer's own order page and admin's drill-down from All Orders, since
  `GET /api/orders/<id>` already allows customer/agent/admin access.

## Known limitations

- **Creating agent accounts has no dedicated UI.** That's `POST
  /api/admin/users` (phase 1) plus `PATCH /api/admin/agents/<id>` to set a
  zone — neither was in this phase's scope per the original plan (only zones,
  rate cards, COD config, all-orders, assign/override, and
  create-for-customer were). Use the `curl` examples in `backend/README.md`,
  or add an admin "create staff" screen later if the UI needs to cover it.
- **No pagination anywhere** (My Orders, All Orders, customer search results
  capped at 20). Fine at the scale this is built/tested for; would need
  addressing before a large real dataset.
- **Bootstrap via CDN, not bundled** — the app won't render correctly
  offline/without the CDN reachable. Trivial to swap for an npm-installed
  copy later if that matters.
