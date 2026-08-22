from app.extensions import db
from app.models import AgentProfile
from app.time_utils import utcnow


def _candidate_query(order):
    query = (
        AgentProfile.query
        .filter_by(zone_id=order.pickup_zone_id, is_available=True)
        # NULLS FIRST so an agent who has never been assigned outranks one
        # with a real (older) timestamp; user_id as a tiebreak, since two
        # NULLs (or two equal timestamps) otherwise have no deterministic
        # order -- without it the "least-recently-assigned" pick would be
        # incidental row order, not a real rule.
        .order_by(AgentProfile.last_assigned_at.asc().nullsfirst(), AgentProfile.user_id.asc())
    )
    # SKIP LOCKED so two orders confirmed in the same zone at nearly the same
    # instant don't both read the same "least-recently-assigned" snapshot and
    # double-book one agent -- a concurrent call just excludes rows another
    # transaction is mid-update on instead of blocking on them. Gated to
    # Postgres (the real deployment target -- see README) since it's the only
    # backend here that reliably supports it; the test suite runs on SQLite,
    # where this is a no-op rather than a portability risk.
    if db.engine.dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    return query


def auto_assign(order):
    """Zone + round-robin assignment.

    Mutates and commits both `order.assigned_agent_id` and the chosen
    AgentProfile.last_assigned_at. Returns the assigned AgentProfile, or None
    if no agent is currently available in the order's pickup zone -- `order`
    is left untouched in that case, safely retryable later via
    POST /api/admin/orders/<id>/auto-assign.

    Deliberately a plain function, not tied to the request/response cycle, so
    it can be called from order confirmation (customer + admin-on-behalf-of),
    the explicit admin retry endpoint, and -- once phase 6 exists -- the
    reschedule flow, without any of them needing to change.

    Not itself a tracked "status": the OrderStatusEnum is delivery-only, so
    this never writes an OrderStatusHistory row, whether the pick here
    succeeds or a human overrides it afterward via manual assignment.
    """
    candidates = _candidate_query(order).all()
    if not candidates:
        return None

    agent = candidates[0]
    agent.last_assigned_at = utcnow()
    order.assigned_agent_id = agent.user_id
    db.session.commit()
    return agent
