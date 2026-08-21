from app.extensions import db
from app.time_utils import utcnow
from app.models.enums import OrderTypeEnum, ZoneRelationEnum


class RateCard(db.Model):
    __tablename__ = "rate_cards"
    __table_args__ = (
        db.UniqueConstraint("order_type", "zone_relation", name="uq_rate_card_type_relation"),
    )

    id = db.Column(db.Integer, primary_key=True)
    order_type = db.Column(db.Enum(OrderTypeEnum, name="order_type_enum"), nullable=False)
    zone_relation = db.Column(db.Enum(ZoneRelationEnum, name="zone_relation_enum"), nullable=False)
    base_charge = db.Column(db.Numeric(10, 2), nullable=False)
    rate_per_kg = db.Column(db.Numeric(10, 2), nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "order_type": self.order_type.value,
            "zone_relation": self.zone_relation.value,
            "base_charge": float(self.base_charge),
            "rate_per_kg": float(self.rate_per_kg),
            "updated_at": self.updated_at.isoformat(),
        }
