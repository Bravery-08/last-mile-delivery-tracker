# System Design Write-Up

## Rate calculation engine

Pricing lives entirely in one function, `price_order()` in `app/orders/pricing.py`, and both `POST /orders/quote` and `POST /orders` (confirm) call it — nothing else in the codebase computes a price. The rate structure itself is two small, fully admin-editable tables: a four-row `rate_cards` matrix (B2B/B2C × intra-zone/inter-zone) holding a base charge and a per-kg rate, and a two-row `cod_surcharge_config` table (flat or percentage, per order type). Nothing is hardcoded — an admin can retune every number without a deploy.

Given a request, the function resolves the pickup and drop area codes to zones, computes volumetric weight as (L×B×H)/5000, bills on whichever of actual or volumetric weight is higher, determines whether the pickup and drop zones match (intra) or differ (inter), looks up the matching rate card row, and — if the order is COD — adds the configured surcharge on top.

The detail worth calling out specifically: `/quote` and confirm run the identical function. Confirm never reads a price field from the request body at all — it recomputes from the order details the client actually submitted, so there is no way to tamper with a quoted price in devtools and have it stick. That is what makes "shown before the customer confirms" a real guarantee rather than a UI nicety. Currency math also runs in `Decimal` rather than `float`, with the incoming JSON weight routed through `str()` before conversion, specifically to avoid binary-float rounding reappearing in a charged amount. The cost of this design is one extra round trip for the quote step — a reasonable trade for closing a price-tampering hole at the API layer rather than relying on the frontend to behave.

## Zone detection approach

Zones are just a table: `zone_areas` maps a pincode or locality code to a zone ID, and an admin populates it by adding rows, not by drawing geo-boundaries. I chose this over a geocoding-API-based approach deliberately — it removes an external dependency and its reliability, cost, and rate-limit risk from the order-creation path entirely, and it matches what the brief actually asks for ("admin manages zones, assigns areas to zones") rather than solving a harder problem the brief didn't pose.

The one edge case worth naming: if a pickup or drop area code isn't mapped to any zone, `resolve_zone()` rejects the order with a 422 rather than guessing a zone or silently defaulting to one. An unserviceable address should fail loudly and immediately, not produce a wrong price or route to the wrong zone.

## Auto-assignment logic

Assignment filters `agent_profiles` to the order's pickup zone and `is_available = true`, then picks whichever agent has gone longest without a new assignment (`last_assigned_at` ascending, nulls first) — plain round robin, not first-match. I skipped GPS/Haversine distance ranking on purpose: the brief specifies "nearest available agent based on current location **or** zone," and that "or" is explicit license to use zone matching alone. Round robin also doesn't depend on an agent's phone reporting accurate GPS or having location permissions granted, which makes it more robust for a first version than a distance-based approach would have been.

If no agent is free in the zone, the order still confirms — `assigned_agent_id` stays null, treated as a normal operating state rather than an error, since a zone briefly running out of free agents is expected. An admin can retry assignment or assign manually once someone frees up. One implementation detail worth mentioning: the candidate query locks rows with `FOR UPDATE SKIP LOCKED`, so two orders confirmed in the same zone within milliseconds of each other can't race onto the same agent.

## Failed delivery handling

A failed delivery goes through the exact same `log_status_change()` path every other status update uses — the order is marked `failed`, the customer is notified over email and SMS, and the status timeline stays intact rather than being overwritten.

The reschedule flow starts when the customer submits a new date: a `reschedule_requests` row is created against that specific failed attempt (linked via `failed_history_id`, since an order can fail more than once before it succeeds), auto-assignment re-runs, and if it finds someone, a new `picked_up` history entry is written to mark re-entry into the delivery pipeline. If it doesn't, the reschedule request is still saved — the customer's ask isn't lost — but the order honestly stays at `failed` rather than claiming an agent is holding a package nobody actually has. Immutable history matters most exactly here: an order that fails, gets rescheduled, and fails again needs every attempt preserved, not collapsed into a single final status, or the delivery record stops meaning anything. Manual assignment and the admin auto-assign retry both close out an open reschedule request the same way, so a stuck order isn't left waiting on the customer to act again before an admin can resolve it.