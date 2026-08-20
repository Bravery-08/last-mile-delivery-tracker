from app.extensions import db
from app.time_utils import utcnow
from app.models.enums import OrderStatusEnum, RoleEnum


class OrderStatusHistory(db.Model):
    __tablename__ = "order_status_history"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    status = db.Column(db.Enum(OrderStatusEnum, name="order_status_enum"), nullable=False)
    changed_by_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    changed_by_role = db.Column(db.Enum(RoleEnum, name="role_enum"), nullable=False)
    note = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    order = db.relationship("Order", back_populates="status_history", foreign_keys=[order_id])
    changed_by = db.relationship("User", foreign_keys=[changed_by_user_id])
