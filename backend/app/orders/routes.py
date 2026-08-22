from flask import Blueprint, request, jsonify
from flask_jwt_extended import get_jwt_identity, get_jwt

from app.extensions import db
from app.auth.decorators import role_required
from app.models import Order, User
from app.models.enums import OrderStatusEnum
from app.orders.validation import validate_order_payload
from app.orders.pricing import price_order
from app.orders.assignment import auto_assign
from app.orders.status import log_status_change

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
    )
    db.session.add(order)
    db.session.commit()

    # phase 5: the timeline's first entry. actor is the customer themselves
    # here (matches customer_id/created_by, both the caller) -- the
    # admin-on-behalf-of-customer path (app/admin/orders.py) logs the same
    # event with the admin as actor instead, since they're who acted.
    customer = db.session.get(User, customer_id)
    log_status_change(order, OrderStatusEnum.created, customer)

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
@role_required("customer", "agent", "admin")
def get_order(order_id):
    """Order detail + status timeline (phase 5). Visible to the order's own
    customer, its assigned agent, and any admin -- everyone else gets 404,
    not 403, same information-hiding rule this route already used pre-phase-5
    (don't reveal that an order id exists to someone who can't see it).

    status_history rides along as an extra key on the same flat dict
    order.to_dict() already returns, not a nested {"order": ...} wrapper --
    existing callers that read top-level fields off this response keep
    working unchanged.
    """
    user_id = int(get_jwt_identity())
    role = get_jwt().get("role")

    order = db.session.get(Order, order_id)
    visible = order is not None and (
        (role == "customer" and order.customer_id == user_id)
        or (role == "agent" and order.assigned_agent_id == user_id)
        or role == "admin"
    )
    if not visible:
        return jsonify({"error": "order not found"}), 404

    payload = order.to_dict()
    payload["status_history"] = [
        {
            "status": h.status.value,
            "changed_by_role": h.changed_by_role.value,
            "note": h.note,
            "created_at": h.created_at.isoformat(),
        }
        # order.status_history is already created_at-ordered -- see the
        # relationship's order_by in app/models/order.py.
        for h in order.status_history
    ]
    return jsonify(payload)
