from app.extensions import db
from app.time_utils import utcnow
from app.models.enums import RoleEnum


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.Enum(RoleEnum, name="role_enum"), nullable=False)
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    agent_profile = db.relationship(
        "AgentProfile",
        back_populates="user",
        uselist=False,
        foreign_keys="AgentProfile.user_id",
    )

    def to_public_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role.value,
            "phone": self.phone,
        }
