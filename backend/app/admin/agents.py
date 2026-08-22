from flask import request, jsonify

from app.extensions import db
from app.auth.decorators import role_required
from app.models import AgentProfile, Zone
from app.admin.routes import admin_bp


def _agent_dict(user, profile):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "zone_id": profile.zone_id,
        "is_available": profile.is_available,
        "current_lat": profile.current_lat,
        "current_lng": profile.current_lng,
        "last_assigned_at": profile.last_assigned_at.isoformat() if profile.last_assigned_at else None,
        "last_location_update": (
            profile.last_location_update.isoformat() if profile.last_location_update else None
        ),
    }


@admin_bp.get("/agents")
@role_required("admin")
def list_agents():
    """All agent accounts (created via POST /api/admin/users with
    role='agent'), optionally filtered by ?zone_id= and/or ?is_available=.
    Backs the agent picker for PATCH /orders/<id>/assign and a general
    on-duty overview.
    """
    query = AgentProfile.query

    zone_id = request.args.get("zone_id")
    if zone_id is not None:
        try:
            zone_id = int(zone_id)
        except ValueError:
            return jsonify({"error": "zone_id must be an integer"}), 422
        query = query.filter(AgentProfile.zone_id == zone_id)

    is_available = request.args.get("is_available")
    if is_available is not None:
        if is_available.lower() not in ("true", "false"):
            return jsonify({"error": "is_available must be 'true' or 'false'"}), 422
        query = query.filter(AgentProfile.is_available == (is_available.lower() == "true"))

    profiles = query.order_by(AgentProfile.user_id).all()
    return jsonify([_agent_dict(p.user, p) for p in profiles])


@admin_bp.patch("/agents/<int:agent_id>")
@role_required("admin")
def update_agent(agent_id):
    """agent_id is the agent's user id -- agent_profiles.user_id is both its
    primary key and its FK to users.id, so there's no separate agent-id
    namespace to track.

    Lets admin set/change an agent's zone (POST /api/admin/users doesn't take
    one, so a freshly created agent starts with zone_id=NULL and can't
    receive auto-assigned orders until this runs at least once) or force
    availability off (e.g. reported sick) without waiting on the agent to
    self-toggle via PATCH /api/agent/availability. Pass zone_id: null to
    explicitly clear an agent's zone.
    """
    profile = db.session.get(AgentProfile, agent_id)
    if not profile:
        return jsonify({"error": "agent not found"}), 404

    data = request.get_json(silent=True) or {}
    if "zone_id" in data:
        zone_id = data["zone_id"]
        if zone_id is not None:
            try:
                zone_id = int(zone_id)
            except (TypeError, ValueError):
                return jsonify({"error": "zone_id must be an integer or null"}), 422
            zone = db.session.get(Zone, zone_id)
            if not zone:
                return jsonify({"error": "unknown zone_id"}), 422
        profile.zone_id = zone_id
    if "is_available" in data:
        profile.is_available = bool(data["is_available"])

    db.session.commit()
    return jsonify(_agent_dict(profile.user, profile))
