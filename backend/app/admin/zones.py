from flask import request, jsonify

from app.extensions import db
from app.auth.decorators import role_required
from app.models import Zone, ZoneArea
from app.admin.routes import admin_bp


@admin_bp.get("/zones")
@role_required("admin")
def list_zones():
    zones = Zone.query.order_by(Zone.name).all()
    return jsonify([z.to_dict() for z in zones])


@admin_bp.post("/zones")
@role_required("admin")
def create_zone():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name is required"}), 422
    if Zone.query.filter_by(name=name).first():
        return jsonify({"error": "zone name already exists"}), 409

    zone = Zone(name=name)
    db.session.add(zone)
    db.session.commit()
    return jsonify(zone.to_dict()), 201


@admin_bp.patch("/zones/<int:zone_id>")
@role_required("admin")
def update_zone(zone_id):
    zone = db.session.get(Zone, zone_id)
    if not zone:
        return jsonify({"error": "zone not found"}), 404

    data = request.get_json(silent=True) or {}
    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            return jsonify({"error": "name must not be empty"}), 422
        existing = Zone.query.filter_by(name=name).first()
        if existing and existing.id != zone.id:
            return jsonify({"error": "zone name already exists"}), 409
        zone.name = name

    db.session.commit()
    return jsonify(zone.to_dict())


# No DELETE for zones -- referenced by zone_areas, agent_profiles, and orders
# (pickup_zone_id/drop_zone_id). Deleting one would either orphan history or
# require cascade rules that are out of scope for this phase. Add an
# is_active flag later if zones need to be retired.


@admin_bp.get("/zones/<int:zone_id>/areas")
@role_required("admin")
def list_zone_areas(zone_id):
    zone = db.session.get(Zone, zone_id)
    if not zone:
        return jsonify({"error": "zone not found"}), 404
    return jsonify([a.to_dict() for a in zone.areas])


@admin_bp.post("/zones/<int:zone_id>/areas")
@role_required("admin")
def map_zone_area(zone_id):
    zone = db.session.get(Zone, zone_id)
    if not zone:
        return jsonify({"error": "zone not found"}), 404

    data = request.get_json(silent=True) or {}
    area_code = (data.get("area_code") or "").strip()
    if not area_code:
        return jsonify({"error": "area_code is required"}), 422

    existing = ZoneArea.query.filter_by(area_code=area_code).first()
    if existing:
        # area_code is globally unique, not unique-per-zone -- a code mapped
        # elsewhere is a conflict, not a silent reassignment. The admin has to
        # explicitly unmap it first so zone-boundary changes stay deliberate.
        return jsonify({
            "error": "area_code already mapped",
            "current_zone_id": existing.zone_id,
        }), 409

    area = ZoneArea(zone_id=zone.id, area_code=area_code)
    db.session.add(area)
    db.session.commit()
    return jsonify(area.to_dict()), 201


@admin_bp.delete("/zones/<int:zone_id>/areas/<int:area_id>")
@role_required("admin")
def unmap_zone_area(zone_id, area_id):
    area = ZoneArea.query.filter_by(id=area_id, zone_id=zone_id).first()
    if not area:
        return jsonify({"error": "area mapping not found"}), 404
    db.session.delete(area)
    db.session.commit()
    return "", 204
