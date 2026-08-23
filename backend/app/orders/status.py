from app.extensions import db
from app.models import OrderStatusHistory
from app.models.enums import OrderStatusEnum

# Agent-driven transitions only. failed -> picked_up (re-entry after a
# customer reschedules) is deliberately absent -- that move is system-
# triggered by phase 6's reschedule flow via log_status_change() directly,
# not something an agent can trigger by PATCHing their own order back to
# life. Admin override (app/admin/orders.py) also skips this map entirely,
# on purpose -- see log_status_change()'s docstring below.
ALLOWED_TRANSITIONS = {
    OrderStatusEnum.created: {OrderStatusEnum.picked_up},
    OrderStatusEnum.picked_up: {OrderStatusEnum.in_transit},
    OrderStatusEnum.in_transit: {OrderStatusEnum.out_for_delivery},
    OrderStatusEnum.out_for_delivery: {OrderStatusEnum.delivered, OrderStatusEnum.failed},
    OrderStatusEnum.delivered: set(),  # terminal
    OrderStatusEnum.failed: set(),  # terminal for this endpoint -- see above
}


class InvalidTransition(Exception):
    """Raised by assert_valid_transition(). Caught in
    app/agent/routes.py:update_order_status and turned into a 409 with the
    current/requested status values in the response body."""

    def __init__(self, current, requested):
        self.current = current
        self.requested = requested
        super().__init__(f"cannot move order from '{current.value}' to '{requested.value}'")


def assert_valid_transition(current_status, new_status):
    """current_status and new_status are both OrderStatusEnum members --
    routes are responsible for converting the raw request string first
    (OrderStatusEnum(status_str), same idiom app/admin/orders.py already
    uses for the ?status= filter) so an unrecognized value never reaches
    here at all.

    Only called from the agent-driven PATCH .../status endpoint. Admin
    override and (phase 6) reschedule re-entry call log_status_change()
    directly and skip this check -- that's the whole point of an override.
    """
    if new_status not in ALLOWED_TRANSITIONS[current_status]:
        raise InvalidTransition(current_status, new_status)


def _queue_notification(order, new_status):
    """Phase 7: hands off to the notify Celery task
    (app/notifications/tasks.py), which renders the per-status template and
    sends email + SMS, logging the outcome to the notifications table.

    new_status.value (a plain string) is passed rather than the enum member
    itself -- Celery serializes task arguments to JSON, and .delay() should
    never depend on how a custom type happens to serialize.

    Imported here rather than at module level purely for import order, not
    circularity: app.notifications.tasks itself imports fine at any point,
    but app/__init__.py:create_app() must configure Celery's Task class
    before app.notifications.tasks is first imported anywhere (see its
    comment) -- a lazy import here means this module never has to care
    whether that's already happened yet.
    """
    from app.notifications.tasks import notify
    notify.delay(order.id, new_status.value)


def log_status_change(order, new_status, actor, note=None):
    """Single write-path for every order status change: the initial
    'created' row at order confirmation, agent-driven transitions, admin
    override, and (from phase 6) reschedule re-entry. Does not itself
    enforce the state machine -- callers that need it call
    assert_valid_transition() first.

    Updates the denormalized order.status and inserts the immutable
    order_status_history row together, then queues the notification.
    order.updated_at is not set manually here -- its `onupdate=utcnow` on
    the model (app/models/order.py) already fires automatically on any
    UPDATE that actually changes the row.
    """
    order.status = new_status

    entry = OrderStatusHistory(
        order_id=order.id,
        status=new_status,
        changed_by_user_id=actor.id,
        changed_by_role=actor.role,
        note=note,
    )
    db.session.add(entry)
    db.session.commit()

    _queue_notification(order, new_status)
    return entry
