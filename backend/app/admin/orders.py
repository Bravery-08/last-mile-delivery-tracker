from flask import request, jsonify
from flask_jwt_extended import get_jwt_identity

from app.extensions import db
from app.auth.decorators import role_required
from app.models import User, Order
from app.models.enums import RoleEnum, OrderStatusEnum
from app.admin.routes import admin_bp
from app.orders.validation import validate_order_payload
from app.orders.pricing import price_order


@admin_bp.get("/orders")
@role_required("admin")
def list_all_orders():
    """All orders across all customers, optionally filtered by status, zone
    (matches either pickup_zone_id or drop_zone_id), and agent -- all three
    are optional query params and combinable.

    Every order is status=created and assigned_agent_id=NULL until phases 4/5
    land, so status/agent filtering has nothing to differentiate yet -- the
    columns and the filter logic are already both correct, there's just only
    one value on offer today. zone_id filtering is useful right now since
    zones exist as of phase 1/2.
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

    order = Order(
        customer_id=customer.id,
        created_by=int(get_jwt_identity()),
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
    return jsonify(order.to_dict()), 201
