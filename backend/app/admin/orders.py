from flask import request, jsonify
from flask_jwt_extended import get_jwt_identity

from app.extensions import db
from app.auth.decorators import role_required
from app.models import User, Order, AgentProfile
from app.models.enums import RoleEnum, OrderStatusEnum
from app.admin.routes import admin_bp
from app.orders.validation import validate_order_payload
from app.orders.pricing import price_order
from app.orders.assignment import auto_assign
from app.orders.status import log_status_change
from app.orders.reschedule import reenter_after_manual_or_retried_assignment
from app.time_utils import utcnow


@admin_bp.get("/orders")
@role_required("admin")
def list_all_orders():
    """All orders across all customers, optionally filtered by status, zone
    (matches either pickup_zone_id or drop_zone_id), and agent -- all three
    are optional query params and combinable.

    assigned_agent_id can be non-null as of phase 4 (auto- or manually
    assigned), so agent_id filtering now has something to differentiate.
    status can now be any OrderStatusEnum value as of phase 5's status
    lifecycle, not just 'created'.
    """
    query = Order.query

    status_str = request.args.get("status")
    if status_str:
        try:
            query = query.filter(Order.status == OrderStatusEnum(status_str))
        except ValueError:
            return jsonify({"error": f"invalid status '{status_str}'"}), 422

    zone_id = request.args.get("zone_id")
    if zone_id is not None:
        try:
            zone_id = int(zone_id)
        except ValueError:
            return jsonify({"error": "zone_id must be an integer"}), 422
        query = query.filter(
            db.or_(Order.pickup_zone_id == zone_id, Order.drop_zone_id == zone_id)
        )

    agent_id = request.args.get("agent_id")
    if agent_id is not None:
        try:
            agent_id = int(agent_id)
        except ValueError:
            return jsonify({"error": "agent_id must be an integer"}), 422
        query = query.filter(Order.assigned_agent_id == agent_id)

    orders = query.order_by(Order.created_at.desc()).all()
    return jsonify([o.to_dict() for o in orders])


@admin_bp.post("/orders")
@role_required("admin")
def create_order_for_customer():
    """Admin-on-behalf-of-customer order creation.

    Reuses the exact same validate_order_payload()/price_order() pair as the
    customer-facing POST /api/orders (app/orders/routes.py:confirm) -- pricing
    can never drift between the two entry points, since both call the same
    two functions. The only difference is who customer_id/created_by end up
    being: here customer_id comes from the request body (and must resolve to
    an actual customer), created_by is the admin's own id.
    """
    data = request.get_json(silent=True) or {}

    customer_id = data.get("customer_id")
    if customer_id is None:
        return jsonify({"error": "customer_id is required"}), 422
    try:
        customer_id = int(customer_id)
    except (TypeError, ValueError):
        return jsonify({"error": "customer_id must be an integer"}), 422

    customer = db.session.get(User, customer_id)
    if not customer or customer.role != RoleEnum.customer:
        return jsonify({"error": "customer_id must refer to an existing customer"}), 422

    clean, err = validate_order_payload(data)
    if err:
        return jsonify({"error": err}), 422

    breakdown = price_order(clean)  # raises PricingError -> handled globally

    admin_id = int(get_jwt_identity())
    order = Order(
        customer_id=customer.id,
        created_by=admin_id,
        order_type=clean["order_type"],
        payment_type=clean["payment_type"],
        pickup_address=clean["pickup_address"],
        pickup_area_code=clean["pickup_area_code"],
        pickup_zone_id=breakdown["pickup_zone_id"],
        drop_address=clean["drop_address"],
        drop_area_code=clean["drop_area_code"],
        drop_zone_id=breakdown["drop_zone_id"],
        length_cm=clean["length_cm"],
        breadth_cm=clean["breadth_cm"],
        height_cm=clean["height_cm"],
        actual_weight_kg=clean["actual_weight_kg"],
        volumetric_weight_kg=breakdown["volumetric_weight_kg"],
        billed_weight_kg=breakdown["billed_weight_kg"],
        base_charge=breakdown["base_charge"],
        cod_surcharge=breakdown["cod_surcharge"],
        total_charge=breakdown["total_charge"],
    )
    db.session.add(order)
    db.session.commit()

    # phase 5: the timeline's first entry, actor is the admin -- they're who
    # actually performed the action here, same distinction created_by/
    # customer_id already draws for this endpoint (see its docstring above).
    admin = db.session.get(User, admin_id)
    log_status_change(order, OrderStatusEnum.created, admin)

    auto_assign(order)  # phase 4 -- same zone + round-robin as the customer flow
    return jsonify(order.to_dict()), 201


@admin_bp.patch("/orders/<int:order_id>/assign")
@role_required("admin")
def manual_assign_order(order_id):
    """Manual override -- picks a specific agent regardless of what
    auto_assign() would have chosen. Deliberately does not hard-block on the
    agent being unavailable or in a different zone from the pickup: that
    would defeat the point of an override endpoint that exists specifically
    for the cases auto-assign can't handle. It validates only that the
    target is a real agent, and returns non-blocking `warnings` for the
    unusual cases instead.

    Also bumps the agent's last_assigned_at, same as auto_assign(), so a
    manually-assigned agent doesn't look artificially overdue and get
    immediately re-picked by the next auto-assign in their zone. Like
    auto_assign(), this never writes an order_status_history row on its
    own -- see app/orders/assignment.py.

    phase 6 exception: if the order is currently 'failed', assigning it an
    agent here IS a re-entry into the delivery lifecycle (see
    app/orders/reschedule.py), so this does log a 'picked_up' history row
    in that one case -- and links the open reschedule_requests row, if
    there is one, so it doesn't sit with new_agent_id NULL forever.
    """
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"error": "order not found"}), 404
    if order.status == OrderStatusEnum.delivered:
        return jsonify({"error": "order already delivered"}), 409

    data = request.get_json(silent=True) or {}
    agent_id = data.get("agent_id")
    if agent_id is None:
        return jsonify({"error": "agent_id is required"}), 422
    try:
        agent_id = int(agent_id)
    except (TypeError, ValueError):
        return jsonify({"error": "agent_id must be an integer"}), 422

    profile = db.session.get(AgentProfile, agent_id)
    if not profile:
        return jsonify({"error": "agent_id does not refer to an existing agent"}), 422

    warnings = []
    if not profile.is_available:
        warnings.append("agent is currently marked unavailable")
    if profile.zone_id != order.pickup_zone_id:
        warnings.append("agent's zone differs from the order's pickup zone")

    order.assigned_agent_id = profile.user_id
    profile.last_assigned_at = utcnow()
    db.session.commit()

    admin = db.session.get(User, int(get_jwt_identity()))
    reenter_after_manual_or_retried_assignment(order, profile.user_id, admin, via="manual assignment")

    return jsonify({"order": order.to_dict(), "warnings": warnings})


@admin_bp.post("/orders/<int:order_id>/auto-assign")
@role_required("admin")
def trigger_auto_assign(order_id):
    """Explicit retry/re-run of auto_assign() -- for orders that got no agent
    at confirm time (every candidate was busy) and need a later retry, or for
    an admin who just wants the round-robin to re-run. "No candidates
    available" is a 200 with assigned: false, not an error -- a zone
    temporarily having nobody free is a normal operating condition.

    phase 6 exception: same as manual_assign_order() above -- if the order
    is currently 'failed' and this retry actually lands an agent, that's a
    re-entry into the lifecycle, so it logs a 'picked_up' history row and
    links the open reschedule_requests row (see app/orders/reschedule.py).
    """
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"error": "order not found"}), 404
    if order.status == OrderStatusEnum.delivered:
        return jsonify({"error": "order already delivered"}), 409

    agent = auto_assign(order)
    if not agent:
        # Same phase-6 staleness issue as app/orders/reschedule.py's
        # reschedule_order(): auto_assign() finding nobody is a no-op on
        # order.assigned_agent_id, which is correct the first time an order
        # is ever assigned (the field starts NULL) but leaves a stale
        # pointer to the previously-failed agent if this retry is for a
        # 'failed' order. Only relevant for 'failed' orders -- for every
        # other status this retry can't find nobody without the field
        # already having been NULL to begin with, since nothing else sets
        # assigned_agent_id without also finding a real agent.
        if order.status == OrderStatusEnum.failed and order.assigned_agent_id is not None:
            order.assigned_agent_id = None
            db.session.commit()
        return jsonify({
            "assigned": False,
            "message": "no available agent in pickup zone",
            "order": order.to_dict(),
        })

    admin = db.session.get(User, int(get_jwt_identity()))
    reenter_after_manual_or_retried_assignment(order, agent.user_id, admin, via="auto-assign retry")

    return jsonify({"assigned": True, "agent_id": agent.user_id, "order": order.to_dict()})


@admin_bp.patch("/orders/<int:order_id>/override-status")
@role_required("admin")
def override_order_status(order_id):
    """Forces order.status to any value, bypassing the state machine in
    app/orders/status.py entirely (no ownership check, no legal-transition
    check) -- for the cases it can't anticipate. `note` is required here
    even though it's optional on the agent endpoint, since this is the one
    write-path with no built-in explanation for why the status jumped.

    Routed through the exact same log_status_change() as every other
    transition and tagged changed_by_role='admin', so the audit trail shows
    it wasn't a normal step even without a dedicated is_override column --
    see log_status_change()'s docstring for why that column doesn't exist.
    """
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"error": "order not found"}), 404

    data = request.get_json(silent=True) or {}
    try:
        new_status = OrderStatusEnum(data.get("status"))
    except ValueError:
        valid = ", ".join(s.value for s in OrderStatusEnum)
        return jsonify({"error": f"status must be one of: {valid}"}), 422

    note = (data.get("note") or "").strip()
    if not note:
        return jsonify({"error": "note is required -- explain why you're overriding"}), 422

    admin = db.session.get(User, int(get_jwt_identity()))
    entry = log_status_change(order, new_status, admin, f"[ADMIN OVERRIDE] {note}")

    return jsonify({"order": order.to_dict(), "history_entry_id": entry.id})
