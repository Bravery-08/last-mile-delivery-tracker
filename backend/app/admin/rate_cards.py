from flask import request, jsonify

from app.extensions import db
from app.auth.decorators import role_required
from app.models import RateCard
from app.admin.routes import admin_bp
from app.admin.validation import parse_non_negative_number


@admin_bp.get("/rate-cards")
@role_required("admin")
def list_rate_cards():
    cards = RateCard.query.order_by(RateCard.order_type, RateCard.zone_relation).all()
    return jsonify([c.to_dict() for c in cards])


# No POST/DELETE -- the 4 (order_type, zone_relation) combinations are fixed
# by the schema's UNIQUE constraint and created by `flask seed-pricing`.
# order_type/zone_relation are identity fields and stay immutable here --
# only base_charge and rate_per_kg are writable.


@admin_bp.put("/rate-cards/<int:card_id>")
@role_required("admin")
def update_rate_card(card_id):
    card = db.session.get(RateCard, card_id)
    if not card:
        return jsonify({"error": "rate card not found"}), 404

    data = request.get_json(silent=True) or {}
    base_charge, err = parse_non_negative_number(data, "base_charge")
    if err:
        return jsonify({"error": err}), 422
    rate_per_kg, err = parse_non_negative_number(data, "rate_per_kg")
    if err:
        return jsonify({"error": err}), 422

    card.base_charge = base_charge
    card.rate_per_kg = rate_per_kg
    db.session.commit()  # updated_at refreshes automatically via the column's onupdate=utcnow
    return jsonify(card.to_dict())
