from app.extensions import db


class AgentProfile(db.Model):
    __tablename__ = "agent_profiles"
    __table_args__ = (
        # auto_assign() (app/orders/assignment.py) filters on exactly this pair
        # on every single order confirmation -- the hottest query path phase 4
        # adds, and worth indexing proactively even at small scale.
        db.Index("ix_agent_profiles_zone_availability", "zone_id", "is_available"),
    )

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    zone_id = db.Column(db.Integer, db.ForeignKey("zones.id"), nullable=True)
    current_lat = db.Column(db.Float, nullable=True)
    current_lng = db.Column(db.Float, nullable=True)
    is_available = db.Column(db.Boolean, default=False, nullable=False)
    last_assigned_at = db.Column(db.DateTime, nullable=True)
    last_location_update = db.Column(db.DateTime, nullable=True)

    user = db.relationship("User", back_populates="agent_profile", foreign_keys=[user_id])
    zone = db.relationship("Zone", back_populates="agents", foreign_keys=[zone_id])
