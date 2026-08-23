"""Phase 7: the notify Celery task that app/orders/status.py's
log_status_change() queues via _queue_notification() -- the one call site
that phase changed (log_status_change() itself didn't).

Renders the per-status template (app/notifications/templates.py) and
sends it over email and SMS via whichever provider adapter is configured
(app/notifications/providers/), logging exactly one `notifications` row
per channel per attempt -- success or failure.

Design call: no automatic Celery retry on the task as a whole. If the
email send succeeds and the SMS send fails (or vice versa), retrying the
whole task would re-send the channel that already went out. Catching
per-channel and logging 'failed' is simpler and avoids double-sends; a
more robust version would split this into two independently-retryable
tasks -- not needed for this phase.
"""
import os

from flask import current_app

from app.extensions import celery, db
from app.models import Order, Notification
from app.models.enums import ChannelEnum, NotificationStatusEnum, OrderStatusEnum
from app.notifications.providers import get_email_provider, get_sms_provider
from app.notifications.templates import render


@celery.task(name="notifications.notify")
def notify(order_id, status_value):
    """status_value is new_status.value -- a plain string, not the enum
    member -- see app/orders/status.py:_queue_notification for why.
    """
    order = db.session.get(Order, order_id)
    if not order:
        return  # order was deleted between queueing and running -- nothing to notify

    order_status = OrderStatusEnum(status_value)
    customer = order.customer
    content = render(order_status.value, order_id=order.id, customer_name=customer.name)

    _send_channel(order.id, ChannelEnum.email, customer.email, order_status.value,
                  content["subject"], content["email_body"])
    _send_channel(order.id, ChannelEnum.sms, customer.phone, order_status.value,
                  None, content["sms_body"])


def _send_channel(order_id, channel, recipient, template, subject, body):
    if not recipient:
        _log(order_id, channel, "", template, NotificationStatusEnum.failed)
        current_app.logger.warning(
            f"notification skipped: order {order_id} has no {channel.value} on file"
        )
        return

    dry_run = os.environ.get("NOTIFY_DRY_RUN", "false").lower() == "true"
    try:
        if dry_run:
            current_app.logger.info(f"[DRY RUN] {channel.value} -> {recipient}: {body}")
        elif channel == ChannelEnum.email:
            get_email_provider()(recipient, subject, body)
        else:
            get_sms_provider()(recipient, body)
        _log(order_id, channel, recipient, template, NotificationStatusEnum.sent)
    except Exception as e:
        # Broad on purpose -- see module docstring's design note. An adapter
        # raises NotificationSendError for an expected failure (a bad API
        # response), but a missing env var, a network timeout, or any other
        # surprise has to be caught here too: this runs inside the same
        # request that just changed the order's status, and a notification
        # failure must never take that down.
        _log(order_id, channel, recipient, template, NotificationStatusEnum.failed)
        current_app.logger.warning(f"notification failed: order {order_id} {channel.value} -- {e}")


def _log(order_id, channel, recipient, template, status):
    db.session.add(Notification(
        order_id=order_id, channel=channel, recipient=recipient,
        template=template, status=status,
    ))
    db.session.commit()
