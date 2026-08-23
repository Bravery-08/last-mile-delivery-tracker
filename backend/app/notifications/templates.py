"""Phase 7: per-status subject/body text for the notify task
(app/notifications/tasks.py). Keyed on OrderStatusEnum .value strings
(app/models/enums.py) -- render() is always called with the plain string,
never the enum member itself, since that's what survives the Celery
JSON-serialization boundary (see app/orders/status.py:_queue_notification).

Deliberately no template for a reschedule *request* itself -- the customer
just submitted it, so they already know. The two events worth notifying on
are still just 'failed' (something went wrong) and 'picked_up' again once
an agent starts the new attempt, and both already run through this same
table since app/orders/reschedule.py re-enters the lifecycle via the same
log_status_change() every other transition uses.
"""

TEMPLATES = {
    "created": {
        "subject": "Order #{order_id} confirmed",
        "email_body": "Hi {customer_name}, your order #{order_id} has been placed. "
                       "We'll notify you at each step.",
        "sms_body": "Order #{order_id} confirmed. Track it in your account.",
    },
    "picked_up": {
        "subject": "Order #{order_id} picked up",
        "email_body": "Your order #{order_id} has been picked up and is on its way.",
        "sms_body": "Order #{order_id} picked up by agent.",
    },
    "in_transit": {
        "subject": "Order #{order_id} in transit",
        "email_body": "Your order #{order_id} is in transit to the destination hub.",
        "sms_body": "Order #{order_id} in transit.",
    },
    "out_for_delivery": {
        "subject": "Order #{order_id} out for delivery",
        "email_body": "Your order #{order_id} is out for delivery today.",
        "sms_body": "Order #{order_id} out for delivery today.",
    },
    "delivered": {
        "subject": "Order #{order_id} delivered",
        "email_body": "Your order #{order_id} has been delivered. Thanks for using us!",
        "sms_body": "Order #{order_id} delivered.",
    },
    "failed": {
        "subject": "Delivery attempt failed for order #{order_id}",
        "email_body": "We couldn't deliver order #{order_id}. Please reschedule from your account.",
        "sms_body": "Delivery failed for order #{order_id}. Please reschedule.",
    },
}


def render(status, **ctx):
    """status is an OrderStatusEnum .value string ('created', 'picked_up', ...).
    Raises KeyError for anything else -- the only caller (app/notifications/
    tasks.py) always derives status from OrderStatusEnum itself, so that
    should never happen in practice.
    """
    template = TEMPLATES[status]
    return {key: text.format(**ctx) for key, text in template.items()}
