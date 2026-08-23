from flask import request, jsonify

from app.extensions import db
from app.models import User
from app.models.enums import RoleEnum
from app.auth.decorators import role_required
from app.admin.routes import admin_bp


def _customer_dict(user):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
    }


@admin_bp.get("/customers")
@role_required("admin")
def list_customers():
    """Customer accounts, optionally filtered by ?search= (matched against
    name or email, case-insensitive substring). Backs the customer picker on
    the phase 8 "create order for customer" screen -- POST /api/admin/orders
    takes a customer_id but, until this endpoint, had no way for the admin
    UI to look one up.

    Capped at 20 results with no pagination -- this is a type-ahead picker,
    not a full customer directory. Narrow the search to find someone specific
    rather than paging through everyone.
    """
    query = User.query.filter_by(role=RoleEnum.customer)

    search = (request.args.get("search") or "").strip()
    if search:
        like = f"%{search}%"
        query = query.filter(db.or_(User.name.ilike(like), User.email.ilike(like)))

    customers = query.order_by(User.name).limit(20).all()
    return jsonify([_customer_dict(c) for c in customers])
