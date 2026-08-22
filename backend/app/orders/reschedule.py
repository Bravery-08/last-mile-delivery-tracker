"""Phase 6: re-entry into the delivery lifecycle after a failed attempt.

Three pieces:

  * reschedule_order() -- the customer-driven flow (POST
    /api/orders/<id>/reschedule in app/orders/routes.py). Callable only once
    the caller has already confirmed order.status == OrderStatusEnum.failed;
    that check (and the 409 it produces otherwise) lives in the route, same
    division of labour as app/orders/status.py's assert_valid_transition()
    vs. the routes that call it.

  * find_open_reschedule() -- looks up the reschedule_requests row (if any)
    still waiting on an agent, for the admin re-entry path below to link to.

  * reenter_after_manual_or_retried_assignment() -- the shared tail for
    app/admin/orders.py's manual_assign_order() and trigger_auto_assign().
    reschedule_order() below only gets an order back to 'picked_up' if
    auto_assign() finds someone free *at reschedule time*; if it doesn't,
    the order is left at 'failed' with the reschedule request on file,
    waiting for an admin to close it out via one of those two endpoints.
    Without this, a failed order that later gets an agent through either
    admin path would end up with an agent attached but stuck at 'failed'
    forever -- agents can't PATCH a failed order back to life themselves
    (see ALLOWED_TRANSITIONS in app/orders/status.py), so nothing would
    ever move it again.
"""

from app.extensions import db
from app.models import OrderStatusHistory, RescheduleRequest
from app.models.enums import OrderStatusEnum
from app.orders.assignment import auto_assign
from app.orders.status import log_status_change


def find_open_reschedule(order_id):
    """Most recent reschedule_requests row for this order that hasn't been
    matched to an agent yet (new_agent_id IS NULL). Best-effort lookup, not
    a precondition -- an admin can reassign a 'failed' order with no
    reschedule request on file at all (see
    reenter_after_manual_or_retried_assignment below), e.g. because they
    arranged the redelivery with the customer directly rather than the
    customer using this endpoint.
    """
    return (
        RescheduleRequest.query
        .filter_by(order_id=order_id, new_agent_id=None)
        .order_by(RescheduleRequest.created_at.desc())
        .first()
    )


def reschedule_order(order, customer, requested_new_date):
    """Records the reschedule request, re-runs auto_assign(), and -- only if
    that finds someone -- re-enters the lifecycle at 'picked_up'. The
    package never left the delivery pipeline after a failed attempt, so a
    fresh attempt resumes from 'picked_up' rather than 'created': there's
    no new physical pickup event to wait for.

    If auto_assign() comes up empty, the reschedule request and the new
    scheduled_delivery_date are still saved -- the customer's ask is never
    lost -- but order.status deliberately stays 'failed' rather than
    claiming 'picked_up' with nobody actually holding the order. An admin
    closes the loop later via PATCH /api/admin/orders/<id>/assign or POST
    /api/admin/orders/<id>/auto-assign, both of which finish this same
    re-entry through reenter_after_manual_or_retried_assignment() below.

    Always links to the MOST RECENT 'failed' history row -- an order can
    fail more than once (fail -> reschedule -> fail again), and each failed
    attempt gets its own reschedule_requests row.

    Returns the new RescheduleRequest (already committed either way).
    """
    failed_entry = (
        OrderStatusHistory.query
        .filter_by(order_id=order.id, status=OrderStatusEnum.failed)
        .order_by(OrderStatusHistory.created_at.desc())
        .first()
    )
    # order.status == 'failed' is only ever reached via log_status_change(),
    # which always writes the matching history row in the same call -- and
    # the route already checked order.status before calling this function --
    # so failed_entry is guaranteed to exist here.

    reschedule = RescheduleRequest(
        order_id=order.id,
        failed_history_id=failed_entry.id,
        requested_new_date=requested_new_date,
    )
    db.session.add(reschedule)
    order.scheduled_delivery_date = requested_new_date
    db.session.commit()  # the customer's ask is durable even if assignment below fails

    agent = auto_assign(order)  # commits internally -- app/orders/assignment.py
    if agent:
        reschedule.new_agent_id = agent.user_id
        db.session.commit()
        log_status_change(
            order, OrderStatusEnum.picked_up, customer,
            note=(
                f"Reassigned to agent {agent.user_id} after reschedule "
                f"to {requested_new_date.isoformat()}"
            ),
        )
    else:
        # auto_assign() found no candidates and, being a no-op in that case
        # (correct for its original phase-4 use on a fresh order, where
        # assigned_agent_id is already NULL), left order.assigned_agent_id
        # exactly as it was -- typically still pointing at the agent who
        # just failed the delivery and may now be unavailable, reassigned
        # elsewhere, or off duty. That's stale here: nobody is currently
        # holding this order, so make that explicit rather than letting a
        # dispatcher read a failed agent's id as an active assignment.
        # status stays 'failed', reschedule.new_agent_id stays NULL -- see
        # the docstring above for how this gets closed out later.
        order.assigned_agent_id = None
        db.session.commit()

    return reschedule


def reenter_after_manual_or_retried_assignment(order, agent_user_id, actor, via):
    """Shared tail for app/admin/orders.py's manual_assign_order() and
    trigger_auto_assign(): when either lands an agent on an order that was
    'failed', that's the same re-entry event reschedule_order() already
    handles for the customer-driven path -- log it the same way, and link
    the open reschedule_requests row if one exists rather than leaving it
    dangling with new_agent_id NULL forever.

    No-op (returns None, changes nothing) unless order.status is currently
    'failed' -- for every other status these two admin endpoints behave
    exactly as phase 4 left them; this never fires for a routine assignment
    of a 'created' order.

    `via` is a short human-readable string ("manual assignment" /
    "auto-assign retry") folded into the history note so the audit trail
    shows which admin action closed the loop.
    """
    if order.status != OrderStatusEnum.failed:
        return None

    open_reschedule = find_open_reschedule(order.id)
    if open_reschedule:
        open_reschedule.new_agent_id = agent_user_id
        db.session.commit()

    return log_status_change(
        order, OrderStatusEnum.picked_up, actor,
        note=f"Reassigned to agent {agent_user_id} after failed delivery (via {via})",
    )
