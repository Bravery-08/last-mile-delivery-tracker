from flask import Blueprint, request, jsonify
from flask_jwt_extended import get_jwt_identity

from app.extensions import db
from app.auth.decorators import role_required
from app.models import Order, AgentProfile, User
from app.models.enums import OrderStatusEnum
from app.orders.status import assert_valid_transition, log_status_change, InvalidTransition
from app.time_utils import utcnow

agent_bp = Blueprint("agent", __name__)


@agent_bp.get("/orders")
@role_required("agent")
def my_orders():
    """The calling agent's own assigned orders. Defaults to active orders
    (excludes delivered/failed); pass ?status=all for full history.
    """
    agent_id = int(get_jwt_identity())
    query = Order.query.filter_by(assigned_agent_id=agent_id)
    if request.args.get("status") != "all":
        query = query.filter(Order.status.notin_([OrderStatusEnum.delivered, OrderStatusEnum.failed]))
    orders = query.order_by(Order.created_at.desc()).all()
    return jsonify([o.to_dict() for o in orders])


@agent_bp.patch("/availability")
@role_required("agent")
def update_availability():
    """Always acts on the caller's own profile via the JWT identity -- no
    :id anywhere in this route, so one agent can never touch another's
    profile by guessing an id.
    """
    agent_id = int(get_jwt_identity())
    profile = db.session.get(AgentProfile, agent_id)
    if not profile:
        return jsonify({"error": "agent profile not found"}), 404

    data = request.get_json(silent=True) or {}
    if "is_available" in data:
        profile.is_available = bool(data["is_available"])
    if "current_lat" in data and "current_lng" in data:
        profile.current_lat = data["current_lat"]
        profile.current_lng = data["current_lng"]
        profile.last_location_update = utcnow()

    db.session.commit()
    return jsonify({
        "is_available": profile.is_available,
        "current_lat": profile.current_lat,
        "current_lng": profile.current_lng,
    })


@agent_bp.patch("/orders/<int:order_id>/status")
@role_required("agent")
def update_order_status(order_id):
    """Agent-driven forward progression through the delivery lifecycle.
    Gated by two independent checks: ownership (must be assigned_agent_id)
    and the state machine in app/orders/status.py -- 403 means "not yours",
    409 means "yours, but that move isn't legal from here". Admin override
    (PATCH /api/admin/orders/<id>/override-status) is the only path that
    skips either check.
    """
    agent_id = int(get_jwt_identity())
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"error": "order not found"}), 404
    if order.assigned_agent_id != agent_id:
        return jsonify({"error": "order is not assigned to you"}), 403

    data = request.get_json(silent=True) or {}
    try:
        new_status = OrderStatusEnum(data.get("status"))
    except ValueError:
        valid = ", ".join(s.value for s in OrderStatusEnum)
        return jsonify({"error": f"status must be one of: {valid}"}), 422

    try:
        assert_valid_transition(order.status, new_status)
    except InvalidTransition as e:
        return jsonify({
            "error": str(e),
            "current_status": e.current.value,
            "requested_status": e.requested.value,
        }), 409

    actor = db.session.get(User, agent_id)
    note = data.get("note")  # optional even for 'failed' -- matches the brief
    entry = log_status_change(order, new_status, actor, note)

    return jsonify({"order": order.to_dict(), "history_entry_id": entry.id})
