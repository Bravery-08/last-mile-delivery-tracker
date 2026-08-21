from flask import request, jsonify

from app.extensions import db
from app.auth.decorators import role_required
from app.models import CODSurchargeConfig
from app.models.enums import OrderTypeEnum, SurchargeTypeEnum
from app.admin.routes import admin_bp
from app.admin.validation import parse_non_negative_number


@admin_bp.get("/cod-surcharge")
@role_required("admin")
def list_cod_config():
    rows = CODSurchargeConfig.query.order_by(CODSurchargeConfig.order_type).all()
    return jsonify([r.to_dict() for r in rows])


# No POST/DELETE -- order_type is the PK, so only B2B and B2C rows can ever
# exist. They're created by `flask seed-pricing`.


@admin_bp.put("/cod-surcharge/<order_type>")
@role_required("admin")
def update_cod_config(order_type):
    try:
        order_type_enum = OrderTypeEnum(order_type)
    except ValueError:
        return jsonify({"error": "order_type must be 'B2B' or 'B2C'"}), 422

    cfg = db.session.get(CODSurchargeConfig, order_type_enum)
    if not cfg:
        return jsonify({"error": "cod surcharge config not found"}), 404

    data = request.get_json(silent=True) or {}
    surcharge_type_str = data.get("surcharge_type")
    if surcharge_type_str not in ("flat", "percentage"):
        return jsonify({"error": "surcharge_type must be 'flat' or 'percentage'"}), 422

    value, err = parse_non_negative_number(data, "value")
    if err:
        return jsonify({"error": err}), 422
    # Not in the original spec -- a sensible default bound. Drop this check if a
    # surcharge could legitimately exceed 100% of the base charge.
    if surcharge_type_str == "percentage" and value > 100:
        return jsonify({"error": "percentage value cannot exceed 100"}), 422

    cfg.surcharge_type = SurchargeTypeEnum(surcharge_type_str)
    cfg.value = value
    db.session.commit()
    return jsonify(cfg.to_dict())
