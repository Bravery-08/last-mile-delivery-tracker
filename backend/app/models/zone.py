from app.extensions import db
from app.time_utils import utcnow


class Zone(db.Model):
    __tablename__ = "zones"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    areas = db.relationship("ZoneArea", back_populates="zone", cascade="all, delete-orphan")
    agents = db.relationship("AgentProfile", back_populates="zone")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "created_at": self.created_at.isoformat(),
        }
