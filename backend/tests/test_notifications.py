"""Phase 7: the notify Celery task, fired via app/orders/status.py's
_queue_notification() every time log_status_change() runs.

TestingConfig sets CELERY_TASK_ALWAYS_EAGER (app/config.py), so
notify.delay(...) executes synchronously, in-process, the instant it's
called -- no real Redis or worker needed. These tests never hit a real
email/SMS API: app.notifications.tasks.get_email_provider /
get_sms_provider are monkeypatched to fakes that just record what they
were called with, via the fake_providers fixture below.
"""
import pytest

from app.models import Notification
from app.models.enums import ChannelEnum, NotificationStatusEnum


def auth(token):
    return {"Authorization": f"Bearer {token}"}


VALID_PAYLOAD = {
    "order_type": "B2C",
    "payment_type": "cod",
    "pickup_address": "12 Anna Salai, Chennai",
    "pickup_area_code": "600001",
    "drop_address": "45 Gandhi Rd, Chennai",
    "drop_area_code": "600002",
    "length_cm": 30,
    "breadth_cm": 20,
    "height_cm": 15,
    "actual_weight_kg": 2,
}


def get_zone_id(client, admin_token, name):
    res = client.get("/api/admin/zones", headers=auth(admin_token))
    return next(z["id"] for z in res.json if z["name"] == name)


def create_agent_and_login(client, admin_token, email, zone_id=None, is_available=True):
    res = client.post(
        "/api/admin/users",
        json={"name": email.split("@")[0], "email": email, "password": "password123", "role": "agent"},
        headers=auth(admin_token),
    )
    agent_id = res.json["id"]
    patch = {"is_available": is_available}
    if zone_id is not None:
        patch["zone_id"] = zone_id
    client.patch(f"/api/admin/agents/{agent_id}", json=patch, headers=auth(admin_token))

    token = client.post(
        "/api/auth/login", json={"email": email, "password": "password123"}
    ).json["access_token"]
    return agent_id, token


def register_and_login_customer(client, email="customer@example.com", phone=None):
    payload = {"name": email.split("@")[0], "email": email, "password": "password123"}
    if phone is not None:
        payload["phone"] = phone
    client.post("/api/auth/register", json=payload)
    return client.post(
        "/api/auth/login", json={"email": email, "password": "password123"}
    ).json["access_token"]


def make_assigned_order(client, admin_token, customer_token):
    """Same helper as test_status_lifecycle.py -- one zone, one available
    agent in it, one order, which auto_assign() hands straight to that
    agent. Returns (order_id, agent_id, agent_token)."""
    north_id = get_zone_id(client, admin_token, "North")
    agent_id, agent_token = create_agent_and_login(client, admin_token, "agent1@example.com", zone_id=north_id)
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    assert order["assigned_agent_id"] == agent_id
    return order["id"], agent_id, agent_token


def notifications_for(app, order_id, template=None):
    with app.app_context():
        query = Notification.query.filter_by(order_id=order_id)
        if template is not None:
            query = query.filter_by(template=template)
        rows = query.order_by(Notification.id).all()
        # Read everything the test needs while still inside the app context --
        # the ORM objects themselves don't survive it.
        return [
            {"channel": r.channel, "recipient": r.recipient, "template": r.template, "status": r.status}
            for r in rows
        ]


@pytest.fixture()
def fake_providers(monkeypatch):
    """Patches the two provider getters app/notifications/tasks.py calls,
    so notify() never touches a real email/SMS API. sent_log records every
    call the fakes receive; also guarantees NOTIFY_DRY_RUN is unset so
    these tests actually exercise the fake providers rather than short-
    circuiting past them.
    """
    monkeypatch.delenv("NOTIFY_DRY_RUN", raising=False)
    sent_log = []

    def fake_email_provider():
        def _send(to, subject, body):
            sent_log.append(("email", to, subject, body))
        return _send

    def fake_sms_provider():
        def _send(to, body):
            sent_log.append(("sms", to, None, body))
        return _send

    monkeypatch.setattr("app.notifications.tasks.get_email_provider", fake_email_provider)
    monkeypatch.setattr("app.notifications.tasks.get_sms_provider", fake_sms_provider)
    return sent_log


@pytest.fixture()
def failing_email_provider(monkeypatch):
    """Alternative to fake_providers for the one test that wants the email
    side to actually blow up -- SMS still isn't patched here on purpose, so
    that test also exercises the "no fake for this channel" path (which
    falls through to the real fast2sms/brevo adapters and fails on the
    missing API key env vars -- still caught the same broad way).
    """
    monkeypatch.delenv("NOTIFY_DRY_RUN", raising=False)

    def broken_email_provider():
        def _send(to, subject, body):
            raise RuntimeError("simulated SMTP outage")
        return _send

    monkeypatch.setattr("app.notifications.tasks.get_email_provider", broken_email_provider)


# ---- order confirmation -----------------------------------------------

def test_confirm_sends_created_notification_on_both_channels(
    app, client, customer_token, seed_pricing_data, fake_providers,
):
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]

    rows = notifications_for(app, order_id, template="created")
    assert {r["channel"] for r in rows} == {ChannelEnum.email, ChannelEnum.sms}
    assert all(r["status"] == NotificationStatusEnum.sent for r in rows)
    assert {c for c, *_ in fake_providers} == {"email", "sms"}


def test_confirm_without_phone_logs_failed_sms_but_still_sends_email(
    app, client, seed_pricing_data, fake_providers,
):
    customer_token = register_and_login_customer(client, "nophone@example.com")  # no phone
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]

    rows = {r["channel"]: r for r in notifications_for(app, order_id, template="created")}
    assert rows[ChannelEnum.email]["status"] == NotificationStatusEnum.sent
    assert rows[ChannelEnum.sms]["status"] == NotificationStatusEnum.failed
    assert rows[ChannelEnum.sms]["recipient"] == ""
    # the missing-recipient case never calls the provider at all
    assert [c for c, *_ in fake_providers] == ["email"]


def test_admin_created_order_notification_goes_to_the_customer_not_the_admin(
    app, client, admin_token, seed_pricing_data, fake_providers,
):
    """The admin-on-behalf-of-customer path (app/admin/orders.py) sets
    created_by to the admin but customer_id to the actual customer --
    notify() must use order.customer (customer_id), not created_by."""
    customer_id = client.post(
        "/api/auth/register",
        json={"name": "Cust", "email": "cust@example.com", "password": "password123", "phone": "9000000001"},
    ).json["id"]
    payload = {**VALID_PAYLOAD, "customer_id": customer_id}
    order_id = client.post("/api/admin/orders", json=payload, headers=auth(admin_token)).json["id"]

    rows = notifications_for(app, order_id, template="created")
    recipients = {r["recipient"] for r in rows}
    assert "9000000001" in recipients
    assert "cust@example.com" in recipients


# ---- agent-driven status updates ---------------------------------------

def test_agent_status_update_sends_notification_for_new_status(
    app, client, admin_token, customer_token, seed_pricing_data, fake_providers,
):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)

    client.patch(f"/api/agent/orders/{order_id}/status", json={"status": "picked_up"}, headers=auth(agent_token))

    rows = notifications_for(app, order_id, template="picked_up")
    assert {r["channel"] for r in rows} == {ChannelEnum.email, ChannelEnum.sms}
    assert all(r["status"] == NotificationStatusEnum.sent for r in rows)
    # plus the "created" pair from order confirmation, untouched
    assert len(notifications_for(app, order_id, template="created")) == 2


def test_full_lifecycle_sends_one_notification_pair_per_status(
    app, client, admin_token, customer_token, seed_pricing_data, fake_providers,
):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)

    for status in ("picked_up", "in_transit", "out_for_delivery", "delivered"):
        client.patch(f"/api/agent/orders/{order_id}/status", json={"status": status}, headers=auth(agent_token))

    for status in ("created", "picked_up", "in_transit", "out_for_delivery", "delivered"):
        assert len(notifications_for(app, order_id, template=status)) == 2


def test_email_send_failure_is_logged_but_status_update_still_succeeds(
    app, client, admin_token, customer_token, seed_pricing_data, failing_email_provider,
):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)

    res = client.patch(
        f"/api/agent/orders/{order_id}/status", json={"status": "picked_up"}, headers=auth(agent_token)
    )
    assert res.status_code == 200  # notification failure never surfaces here
    assert res.json["order"]["status"] == "picked_up"

    rows = {r["channel"]: r for r in notifications_for(app, order_id, template="picked_up")}
    assert rows[ChannelEnum.email]["status"] == NotificationStatusEnum.failed


# ---- admin override + reschedule re-entry -------------------------------

def test_admin_override_sends_notification(
    app, client, admin_token, customer_token, seed_pricing_data, fake_providers,
):
    order_id, _agent_id, _agent_token = make_assigned_order(client, admin_token, customer_token)

    client.patch(
        f"/api/admin/orders/{order_id}/override-status",
        json={"status": "delivered", "note": "phone-confirmed by customer"},
        headers=auth(admin_token),
    )

    rows = notifications_for(app, order_id, template="delivered")
    assert {r["channel"] for r in rows} == {ChannelEnum.email, ChannelEnum.sms}


def test_reschedule_reentry_sends_picked_up_notification(
    app, client, admin_token, customer_token, seed_pricing_data, fake_providers,
):
    from datetime import timedelta
    from app.time_utils import today

    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    for status in ("picked_up", "in_transit", "out_for_delivery", "failed"):
        client.patch(f"/api/agent/orders/{order_id}/status", json={"status": status}, headers=auth(agent_token))

    # A second, available agent in the same zone so auto_assign() inside
    # reschedule_order() actually finds someone and re-enters at picked_up
    # (rather than leaving the order at 'failed' -- see app/orders/reschedule.py).
    north_id = get_zone_id(client, admin_token, "North")
    create_agent_and_login(client, admin_token, "agent2@example.com", zone_id=north_id)

    new_date = (today() + timedelta(days=3)).isoformat()
    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": new_date},
        headers=auth(customer_token),
    )
    assert res.json["reschedule"]["reassigned"] is True

    # two picked_up pairs now: the original assignment, and this re-entry
    rows = notifications_for(app, order_id, template="picked_up")
    assert len(rows) == 4


# ---- dry run -------------------------------------------------------------

def test_dry_run_logs_sent_without_calling_any_provider(
    app, client, admin_token, customer_token, seed_pricing_data, monkeypatch,
):
    monkeypatch.setenv("NOTIFY_DRY_RUN", "true")

    def blow_up():
        raise AssertionError("dry run must not call a real provider getter")

    monkeypatch.setattr("app.notifications.tasks.get_email_provider", blow_up)
    monkeypatch.setattr("app.notifications.tasks.get_sms_provider", blow_up)

    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]

    rows = notifications_for(app, order_id, template="created")
    assert all(r["status"] == NotificationStatusEnum.sent for r in rows)
