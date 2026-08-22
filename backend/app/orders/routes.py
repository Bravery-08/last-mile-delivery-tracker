from flask import Blueprint, request, jsonify
from flask_jwt_extended import get_jwt_identity

from app.extensions import db
from app.auth.decorators import role_required
from app.models import Order
from app.orders.validation import validate_order_payload
from app.orders.pricing import price_order
from app.orders.assignment import auto_assign

orders_bp = Blueprint("orders", __name__)


def _serialize_quote(clean, breakdown):
    return {
        "order_type": clean["order_type"].value,
        "payment_type": clean["payment_type"].value,
        "pickup_address": clean["pickup_address"],
        "pickup_area_code": clean["pickup_area_code"],
        "drop_address": clean["drop_address"],
        "drop_area_code": clean["drop_area_code"],
        "length_cm": clean["length_cm"],
        "breadth_cm": clean["breadth_cm"],
        "height_cm": clean["height_cm"],
        "actual_weight_kg": clean["actual_weight_kg"],
        "pickup_zone_id": breakdown["pickup_zone_id"],
        "drop_zone_id": breakdown["drop_zone_id"],
        "zone_relation": breakdown["zone_relation"],
        "volumetric_weight_kg": breakdown["volumetric_weight_kg"],
        "billed_weight_kg": breakdown["billed_weight_kg"],
        "base_charge": float(breakdown["base_charge"]),
        "cod_surcharge": float(breakdown["cod_surcharge"]),
        "total_charge": float(breakdown["total_charge"]),
    }


@orders_bp.post("/quote")
@role_required("customer", "admin")
def quote():
    # Opened to admin too (not just customer, per the original API table) --
    # the admin create-order-for-customer form (phase 8) needs live pricing
    # as well, and quote has no side effects either way.
    data = request.get_json(silent=True) or {}
    clean, err = validate_order_payload(data)
    if err:
        return jsonify({"error": err}), 422

    breakdown = price_order(clean)  # raises PricingError -> handled globally
    return jsonify(_serialize_quote(clean, breakdown))


@orders_bp.post("")
@role_required("customer")
def confirm():
    data = request.get_json(silent=True) or {}
    clean, err = validate_order_payload(data)
    if err:
        return jsonify({"error": err}), 422

    # price_order only ever reads the keys in REQUIRED_FIELDS (see
    # app/orders/validation.py) -- a client-sent base_charge/cod_surcharge/
    # total_charge in the request body is simply never looked at, let alone
    # trusted. The server-computed breakdown below is the only price that
    # ever reaches the database.
    breakdown = price_order(clean)

    customer_id = int(get_jwt_identity())
    order = Order(
        customer_id=customer_id,
        created_by=customer_id,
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
        # status defaults to OrderStatusEnum.created (see app/models/order.py).
        # No order_status_history row gets written here -- phase 5 owns the
        # history log, and assignment (below) isn't a tracked status either
        # way, per app/orders/assignment.py.
    )
    db.session.add(order)
    db.session.commit()
    auto_assign(order)  # phase 4: zone + round-robin; leaves assigned_agent_id
    # NULL (not an error) if nobody's free -- an admin can retry it later via
    # POST /api/admin/orders/<id>/auto-assign.
    return jsonify(order.to_dict()), 201


@orders_bp.get("")
@role_required("customer")
def list_orders():
    customer_id = int(get_jwt_identity())
    orders = (
        Order.query.filter_by(customer_id=customer_id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return jsonify([o.to_dict() for o in orders])


@orders_bp.get("/<int:order_id>")
@role_required("customer")
def get_order(order_id):
    customer_id = int(get_jwt_identity())
    # filter by customer_id too, not just id -- otherwise any authenticated
    # customer could read any order just by guessing sequential IDs.
    order = Order.query.filter_by(id=order_id, customer_id=customer_id).first()
    if not order:
        return jsonify({"error": "order not found"}), 404
    return jsonify(order.to_dict())
