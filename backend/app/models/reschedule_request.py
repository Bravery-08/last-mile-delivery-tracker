from app.extensions import db
from app.time_utils import utcnow


class RescheduleRequest(db.Model):
    __tablename__ = "reschedule_requests"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    failed_history_id = db.Column(db.Integer, db.ForeignKey("order_status_history.id"), nullable=False)
    requested_new_date = db.Column(db.Date, nullable=False)
    new_agent_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    order = db.relationship("Order", back_populates="reschedule_requests")
    failed_history = db.relationship("OrderStatusHistory")
    new_agent = db.relationship("User", foreign_keys=[new_agent_id])
