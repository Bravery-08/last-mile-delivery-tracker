from app.extensions import db
from app.time_utils import utcnow
from app.models.enums import ChannelEnum, NotificationStatusEnum


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    channel = db.Column(db.Enum(ChannelEnum, name="channel_enum"), nullable=False)
    recipient = db.Column(db.String(255), nullable=False)
    template = db.Column(db.String(100), nullable=False)
    status = db.Column(db.Enum(NotificationStatusEnum, name="notification_status_enum"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    order = db.relationship("Order")
