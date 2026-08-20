from flask import Blueprint, request, jsonify

from app.extensions import db, bcrypt
from app.auth.decorators import role_required
from app.models import User, AgentProfile
from app.models.enums import RoleEnum

admin_bp = Blueprint("admin", __name__)


@admin_bp.post("/users")
@role_required("admin")
def create_staff_user():
    data = request.get_json(silent=True) or {}
    role_str = data.get("role")
    if role_str not in ("agent", "admin"):
        return jsonify({"error": "role must be 'agent' or 'admin'"}), 422

    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not name or not email or not password:
        return jsonify({"error": "name, email and password are required"}), 422
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "email already registered"}), 409

    user = User(
        name=name,
        email=email,
        password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
        role=RoleEnum(role_str),
        phone=data.get("phone"),
    )
    db.session.add(user)
    db.session.flush()  # populate user.id before creating the agent profile

    if user.role == RoleEnum.agent:
        db.session.add(AgentProfile(user_id=user.id, is_available=False))

    db.session.commit()
    return jsonify(user.to_public_dict()), 201
