# System design write-up — draft outline

**Not the final write-up.** This is a section-by-section scaffold — what to
say and where the supporting detail lives in the actual code — so turning it
into your own 800-word prose is fast. Write the real thing in your own
words; this deliverable is what's supposed to demonstrate you understand
your own system, not mine.

Target: 800 words max. Suggested budget below sums to ~750, leaving room to
tighten rather than cut something out entirely.

---

## Rate calculation engine (~200 words)

- **What:** admin-configurable `rate_cards` — a 4-row matrix
  (`order_type` × `zone_relation`, i.e. B2B/B2C × intra/inter), plus
  `cod_surcharge_config` (flat or percentage, per `order_type`), both edited
  by admin, both read fresh on every quote — no hardcoded pricing anywhere.
- **How a price gets computed** (`app/orders/pricing.py:price_order()`):
  resolve zones from area codes → volumetric weight
  `(L×B×H)/5000` → bill on the higher of actual vs. volumetric →
  look up the matching rate card → add COD surcharge if applicable.
- **The detail worth a sentence of its own:** `/orders/quote` and `/orders`
  (confirm) call the *exact same function*. The confirm endpoint recomputes
  the price from the submitted order fields rather than trusting anything
  the quote call returned — there is no price field in the request body
  this function ever reads. That's what actually makes "shown before the
  customer confirms" safe rather than just a UI nicety.
- **One more precision note if you have room:** currency math runs in
  `Decimal`, and `billed_weight` (a plain float from JSON) is routed through
  `str()` before being promoted to `Decimal` — avoids binary-float noise
  silently reappearing in charged amounts.
- **Trade-off to name:** the two-step quote/confirm costs one extra round
  trip in exchange for closing a client-side price-tampering hole.

## Zone detection approach (~150 words)

- **What:** `zone_areas` — a flat pincode/locality-code → zone mapping
  table, admin-managed, not geo-boundary polygons.
- **Why:** no geocoding API dependency, no external-service reliability
  risk, and admin extends coverage by adding a row, not drawing a shape.
  Trivial to reason about and trivial to seed for a demo.
- **Edge case:** an order whose pickup or drop area code isn't mapped to any
  zone gets rejected at `422` (`resolve_zone()`) rather than the system
  guessing or silently defaulting to some zone.
- **If you have room:** worth one line on why this is *good enough* for the
  brief's actual requirement ("admin manages zones, assigns areas to
  zones") rather than a corner cut — the brief describes exactly this
  mapping-table model.

## Auto-assignment logic (~200 words)

- **What:** filter `agent_profiles` to the pickup zone + `is_available`,
  pick whoever has gone longest without an assignment
  (`last_assigned_at ASC NULLS FIRST`) — round robin, not first-match.
- **Why not GPS/Haversine distance:** the brief says "current location **or**
  zone" — that "or" is explicit permission to skip live location tracking
  entirely. Zone + round robin doesn't depend on agents' phones reporting
  accurate GPS, battery, or location permissions being granted, which makes
  it more reliable for a v1 than it might first look like a corner cut.
- **Fallback:** no available agent in the zone → order confirms anyway with
  `assigned_agent_id = null`; not an error, since a zone temporarily having
  nobody free is a normal operating condition, not an exceptional one.
  Admin can retry (`POST /admin/orders/<id>/auto-assign`) or manually assign
  once someone's free.
- **If you have room — a concurrency detail that shows depth:** the
  candidate query uses `FOR UPDATE SKIP LOCKED` on Postgres, so two orders
  confirmed in the same zone within milliseconds of each other can't both
  land on the same agent.

## Failed delivery handling (~200 words)

- **What happens on failure:** agent marks the order `failed` through the
  same `log_status_change()` path every status update uses; customer is
  notified (email + SMS); the timeline stays intact.
- **Reschedule flow:** customer submits a new date →
  `reschedule_requests` row recorded against *that specific* failed attempt
  (`failed_history_id`) → `auto_assign()` re-runs → if it succeeds, a new
  `picked_up` history row is written. If nobody's free, the reschedule
  request is still saved but the order honestly stays at `failed` rather
  than claiming an agent has the package when none does.
- **Why immutable history matters *here specifically*:** an order that
  fails twice before eventually succeeding needs the *complete* attempt
  history preserved — every failed attempt, every reschedule, every
  re-assignment — not just a final "delivered" status that erases how it
  got there. That's the concrete case the brief's "immutable tracking
  history" requirement is actually protecting against, not an abstract
  audit-trail nicety.
- **Admin escape hatches:** manual assign and retry-auto-assign both also
  close out a `failed` order's open reschedule request, so an admin isn't
  blocked waiting on the customer to act first.

---

## Before you submit

- [ ] Read it out loud once — the bullets above are notes, not sentences;
      make sure it reads as prose, not a list with the dashes removed.
- [ ] Word count ≤ 800.
- [ ] All four required topics present.
- [ ] Delete this file's "Before you submit" section and the top disclaimer
      once you're happy with it — they're scaffolding, not part of the
      deliverable.
