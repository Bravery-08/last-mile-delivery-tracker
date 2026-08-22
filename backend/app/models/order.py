from app.extensions import db
from app.time_utils import utcnow
from app.models.enums import OrderTypeEnum, PaymentTypeEnum, OrderStatusEnum


class Order(db.Model):
    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    order_type = db.Column(db.Enum(OrderTypeEnum, name="order_type_enum"), nullable=False)
    payment_type = db.Column(db.Enum(PaymentTypeEnum, name="payment_type_enum"), nullable=False)

    pickup_address = db.Column(db.Text, nullable=False)
    pickup_area_code = db.Column(db.String(20), nullable=False)
    pickup_zone_id = db.Column(db.Integer, db.ForeignKey("zones.id"), nullable=False)

    drop_address = db.Column(db.Text, nullable=False)
    drop_area_code = db.Column(db.String(20), nullable=False)
    drop_zone_id = db.Column(db.Integer, db.ForeignKey("zones.id"), nullable=False)

    length_cm = db.Column(db.Float, nullable=False)
    breadth_cm = db.Column(db.Float, nullable=False)
    height_cm = db.Column(db.Float, nullable=False)
    actual_weight_kg = db.Column(db.Float, nullable=False)
    volumetric_weight_kg = db.Column(db.Float, nullable=False)
    billed_weight_kg = db.Column(db.Float, nullable=False)

    base_charge = db.Column(db.Numeric(10, 2), nullable=False)
    cod_surcharge = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    total_charge = db.Column(db.Numeric(10, 2), nullable=False)

    status = db.Column(
        db.Enum(OrderStatusEnum, name="order_status_enum"),
        nullable=False,
        default=OrderStatusEnum.created,
    )

    assigned_agent_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    scheduled_delivery_date = db.Column(db.Date, nullable=True)

    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    customer = db.relationship("User", foreign_keys=[customer_id])
    creator = db.relationship("User", foreign_keys=[created_by])
    assigned_agent = db.relationship("User", foreign_keys=[assigned_agent_id])
    pickup_zone = db.relationship("Zone", foreign_keys=[pickup_zone_id])
    drop_zone = db.relationship("Zone", foreign_keys=[drop_zone_id])

    status_history = db.relationship(
        "OrderStatusHistory",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.created_at",
    )

    # phase 6 -- mirrors status_history above. Populated by
    # app/orders/reschedule.py; surfaced on GET /orders/<id> alongside
    # status_history (see app/orders/routes.py:get_order).
    reschedule_requests = db.relationship(
        "RescheduleRequest",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="RescheduleRequest.created_at",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "created_by": self.created_by,
            "order_type": self.order_type.value,
            "payment_type": self.payment_type.value,
            "pickup_address": self.pickup_address,
            "pickup_area_code": self.pickup_area_code,
            "pickup_zone_id": self.pickup_zone_id,
            "drop_address": self.drop_address,
            "drop_area_code": self.drop_area_code,
            "drop_zone_id": self.drop_zone_id,
            "length_cm": self.length_cm,
            "breadth_cm": self.breadth_cm,
            "height_cm": self.height_cm,
            "actual_weight_kg": self.actual_weight_kg,
            "volumetric_weight_kg": self.volumetric_weight_kg,
            "billed_weight_kg": self.billed_weight_kg,
            "base_charge": float(self.base_charge),
            "cod_surcharge": float(self.cod_surcharge),
            "total_charge": float(self.total_charge),
            "status": self.status.value,
            "assigned_agent_id": self.assigned_agent_id,
            "scheduled_delivery_date": (
                self.scheduled_delivery_date.isoformat() if self.scheduled_delivery_date else None
            ),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
