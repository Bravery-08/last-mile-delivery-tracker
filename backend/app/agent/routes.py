from flask import Blueprint, request, jsonify
from flask_jwt_extended import get_jwt_identity

from app.extensions import db
from app.auth.decorators import role_required
from app.models import Order, AgentProfile
from app.models.enums import OrderStatusEnum
from app.time_utils import utcnow

agent_bp = Blueprint("agent", __name__)


@agent_bp.get("/orders")
@role_required("agent")
def my_orders():
    """The calling agent's own assigned orders. Defaults to active orders
    (excludes delivered/failed); pass ?status=all for full history.

    Phase 5 owns PATCH .../status -- an agent can see their queue here, but
    can't update delivery status until that phase lands.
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
