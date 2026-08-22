from datetime import date, timedelta

# Same UTC-based "today" the server itself uses (app/time_utils.py) --
# comparing against Python's local date.today() here instead would make
# the "today"/"yesterday" rejection tests flaky whenever the test runner's
# local timezone and the server's UTC clock disagree on the calendar date.
from app.time_utils import today as server_today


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


def future_date(days):
    return (server_today() + timedelta(days=days)).isoformat()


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


def register_and_login_customer(client, email="other_customer@example.com"):
    client.post(
        "/api/auth/register",
        json={"name": email.split("@")[0], "email": email, "password": "password123"},
    )
    return client.post(
        "/api/auth/login", json={"email": email, "password": "password123"}
    ).json["access_token"]


def make_assigned_order(client, admin_token, customer_token, agent_email="agent1@example.com"):
    """One zone, one available agent in it, one order -- auto-assigned to
    that agent. Returns (order_id, agent_id, agent_token)."""
    north_id = get_zone_id(client, admin_token, "North")
    agent_id, agent_token = create_agent_and_login(client, admin_token, agent_email, zone_id=north_id)
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    assert order["assigned_agent_id"] == agent_id
    return order["id"], agent_id, agent_token


def make_failed_order(client, admin_token, customer_token, agent_email="agent1@example.com"):
    """Walks a freshly-assigned order through the full lifecycle to
    'failed'. Returns (order_id, agent_id, agent_token)."""
    order_id, agent_id, agent_token = make_assigned_order(client, admin_token, customer_token, agent_email)
    for status in ("picked_up", "in_transit", "out_for_delivery"):
        client.patch(f"/api/agent/orders/{order_id}/status", json={"status": status}, headers=auth(agent_token))
    res = client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "failed", "note": "customer not home"},
        headers=auth(agent_token),
    )
    assert res.status_code == 200
    return order_id, agent_id, agent_token


# ---- POST /api/orders/<id>/reschedule -- happy paths -----------------------

def test_reschedule_reassigns_the_only_available_agent_and_moves_to_picked_up(
    client, admin_token, customer_token, seed_pricing_data,
):
    """The agent who failed the delivery is still marked available (nothing
    auto-toggles that off), so round-robin can and does pick them again."""
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)

    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )
    assert res.status_code == 200, res.json
    assert res.json["order"]["status"] == "picked_up"
    assert res.json["order"]["assigned_agent_id"] == agent_id
    assert res.json["order"]["scheduled_delivery_date"] == future_date(2)
    assert res.json["reschedule"]["new_agent_id"] == agent_id
    assert res.json["reschedule"]["reassigned"] is True


def test_reschedule_prefers_a_never_assigned_agent_over_the_one_who_failed(
    client, admin_token, customer_token, seed_pricing_data,
):
    """Round robin (NULLS FIRST on last_assigned_at) should favour a second
    agent who's never been assigned over the one who just failed and
    already has a real last_assigned_at timestamp."""
    order_id, agent1_id, _agent1_token = make_failed_order(client, admin_token, customer_token)
    north_id = get_zone_id(client, admin_token, "North")
    agent2_id, _agent2_token = create_agent_and_login(client, admin_token, "agent2@example.com", zone_id=north_id)

    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )
    assert res.status_code == 200
    assert res.json["order"]["assigned_agent_id"] == agent2_id
    assert agent2_id != agent1_id


def test_reschedule_no_agent_available_keeps_status_failed_but_saves_the_request(
    client, admin_token, customer_token, seed_pricing_data,
):
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    client.patch(f"/api/admin/agents/{agent_id}", json={"is_available": False}, headers=auth(admin_token))

    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(4)},
        headers=auth(customer_token),
    )
    assert res.status_code == 200, res.json
    assert res.json["order"]["status"] == "failed"
    assert res.json["order"]["assigned_agent_id"] is None
    assert res.json["order"]["scheduled_delivery_date"] == future_date(4)
    assert res.json["reschedule"]["new_agent_id"] is None
    assert res.json["reschedule"]["reassigned"] is False


# ---- validation / auth / state guards ---------------------------------------

def test_reschedule_requires_customer_role(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_failed_order(client, admin_token, customer_token)
    body = {"requested_new_date": future_date(2)}

    res = client.post(f"/api/orders/{order_id}/reschedule", json=body, headers=auth(agent_token))
    assert res.status_code == 403

    res = client.post(f"/api/orders/{order_id}/reschedule", json=body, headers=auth(admin_token))
    assert res.status_code == 403


def test_reschedule_requires_auth(client):
    res = client.post("/api/orders/1/reschedule", json={"requested_new_date": future_date(2)})
    assert res.status_code == 401


def test_reschedule_wrong_customer_gets_404(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    other_token = register_and_login_customer(client)

    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(other_token),
    )
    assert res.status_code == 404


def test_reschedule_unknown_order_gets_404(client, customer_token):
    res = client.post(
        "/api/orders/999999/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )
    assert res.status_code == 404


def test_reschedule_requires_order_to_be_failed(client, customer_token, seed_pricing_data):
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]

    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )
    assert res.status_code == 409


def test_reschedule_missing_date_rejected(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    res = client.post(f"/api/orders/{order_id}/reschedule", json={}, headers=auth(customer_token))
    assert res.status_code == 422


def test_reschedule_invalid_date_format_rejected(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": "not-a-date"},
        headers=auth(customer_token),
    )
    assert res.status_code == 422


def test_reschedule_past_date_rejected(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": yesterday},
        headers=auth(customer_token),
    )
    assert res.status_code == 422


def test_reschedule_todays_date_rejected(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    res = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": date.today().isoformat()},
        headers=auth(customer_token),
    )
    assert res.status_code == 422


def test_double_reschedule_after_a_successful_one_is_rejected(
    client, admin_token, customer_token, seed_pricing_data,
):
    """After a successful reschedule the order is 'picked_up', not 'failed'
    -- a second call hits the same 409 as any other non-failed order,
    which is what stops a double-submit from reassigning twice."""
    order_id, _agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    first = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(3)},
        headers=auth(customer_token),
    )
    assert second.status_code == 409


# ---- history / audit trail ---------------------------------------------------

def test_reschedule_writes_picked_up_history_entry_with_customer_as_actor(
    client, admin_token, customer_token, seed_pricing_data,
):
    order_id, _agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )

    res = client.get(f"/api/orders/{order_id}", headers=auth(customer_token))
    history = res.json["status_history"]
    assert [h["status"] for h in history] == ["created", "picked_up", "in_transit", "out_for_delivery", "failed", "picked_up"]
    last = history[-1]
    assert last["changed_by_role"] == "customer"
    assert "reassigned" in last["note"].lower()


def test_reschedule_no_agent_available_writes_no_new_history_entry(
    client, admin_token, customer_token, seed_pricing_data,
):
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    client.patch(f"/api/admin/agents/{agent_id}", json={"is_available": False}, headers=auth(admin_token))

    client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )

    res = client.get(f"/api/orders/{order_id}", headers=auth(customer_token))
    history = res.json["status_history"]
    assert [h["status"] for h in history] == ["created", "picked_up", "in_transit", "out_for_delivery", "failed"]


def test_order_detail_includes_reschedule_requests(client, admin_token, customer_token, seed_pricing_data):
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )

    res = client.get(f"/api/orders/{order_id}", headers=auth(customer_token))
    reschedules = res.json["reschedule_requests"]
    assert len(reschedules) == 1
    assert reschedules[0]["requested_new_date"] == future_date(2)
    assert reschedules[0]["new_agent_id"] == agent_id
    assert reschedules[0]["failed_history_id"] is not None


def test_reschedule_links_to_the_most_recent_failed_attempt(
    app, client, admin_token, customer_token, seed_pricing_data,
):
    order_id, agent_id, agent_token = make_failed_order(client, admin_token, customer_token)

    r1 = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )
    assert r1.status_code == 200

    for status in ("in_transit", "out_for_delivery"):
        client.patch(f"/api/agent/orders/{order_id}/status", json={"status": status}, headers=auth(agent_token))
    client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "failed", "note": "failed again"},
        headers=auth(agent_token),
    )

    r2 = client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(5)},
        headers=auth(customer_token),
    )
    assert r2.status_code == 200

    with app.app_context():
        from app.models import OrderStatusHistory, RescheduleRequest
        from app.models.enums import OrderStatusEnum

        failed_entries = (
            OrderStatusHistory.query
            .filter_by(order_id=order_id, status=OrderStatusEnum.failed)
            .order_by(OrderStatusHistory.created_at)
            .all()
        )
        assert len(failed_entries) == 2

        reschedules = (
            RescheduleRequest.query
            .filter_by(order_id=order_id)
            .order_by(RescheduleRequest.created_at)
            .all()
        )
        assert len(reschedules) == 2
        assert reschedules[0].failed_history_id == failed_entries[0].id
        assert reschedules[1].failed_history_id == failed_entries[1].id
        assert reschedules[0].failed_history_id != reschedules[1].failed_history_id


# ---- admin re-entry: PATCH /api/admin/orders/<id>/assign --------------------

def test_manual_assign_reenters_picked_up_and_links_the_open_reschedule(
    client, admin_token, customer_token, seed_pricing_data,
):
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    client.patch(f"/api/admin/agents/{agent_id}", json={"is_available": False}, headers=auth(admin_token))

    # customer reschedules but nobody's free -- leaves an open reschedule request
    client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )

    north_id = get_zone_id(client, admin_token, "North")
    agent2_id, _agent2_token = create_agent_and_login(client, admin_token, "agent2@example.com", zone_id=north_id)

    res = client.patch(
        f"/api/admin/orders/{order_id}/assign",
        json={"agent_id": agent2_id},
        headers=auth(admin_token),
    )
    assert res.status_code == 200
    assert res.json["order"]["status"] == "picked_up"
    assert res.json["order"]["assigned_agent_id"] == agent2_id

    detail = client.get(f"/api/orders/{order_id}", headers=auth(customer_token)).json
    assert detail["reschedule_requests"][0]["new_agent_id"] == agent2_id
    assert detail["status_history"][-1]["changed_by_role"] == "admin"
    assert detail["status_history"][-1]["status"] == "picked_up"


def test_manual_assign_reenters_even_with_no_reschedule_request_on_file(
    client, admin_token, customer_token, seed_pricing_data,
):
    """Admin can manually reassign a failed order directly, without the
    customer ever having called the reschedule endpoint."""
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)

    res = client.patch(
        f"/api/admin/orders/{order_id}/assign",
        json={"agent_id": agent_id},
        headers=auth(admin_token),
    )
    assert res.status_code == 200
    assert res.json["order"]["status"] == "picked_up"

    detail = client.get(f"/api/orders/{order_id}", headers=auth(customer_token)).json
    assert detail["reschedule_requests"] == []
    assert detail["status_history"][-1]["status"] == "picked_up"


def test_manual_assign_does_not_affect_non_failed_orders(
    client, admin_token, customer_token, seed_pricing_data,
):
    """Regression: phase 4's original behaviour (no status change, no new
    history row) must be untouched for orders that were never 'failed'."""
    order_id, agent1_id, _agent1_token = make_assigned_order(client, admin_token, customer_token)
    north_id = get_zone_id(client, admin_token, "North")
    agent2_id, _agent2_token = create_agent_and_login(client, admin_token, "agent2@example.com", zone_id=north_id)

    res = client.patch(
        f"/api/admin/orders/{order_id}/assign",
        json={"agent_id": agent2_id},
        headers=auth(admin_token),
    )
    assert res.status_code == 200
    assert res.json["order"]["status"] == "created"

    detail = client.get(f"/api/orders/{order_id}", headers=auth(customer_token)).json
    assert [h["status"] for h in detail["status_history"]] == ["created"]


# ---- admin re-entry: POST /api/admin/orders/<id>/auto-assign ----------------

def test_auto_assign_retry_reenters_picked_up_for_a_failed_order(
    client, admin_token, customer_token, seed_pricing_data,
):
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    client.patch(f"/api/admin/agents/{agent_id}", json={"is_available": False}, headers=auth(admin_token))

    client.post(
        f"/api/orders/{order_id}/reschedule",
        json={"requested_new_date": future_date(2)},
        headers=auth(customer_token),
    )  # no agent free yet -- stays 'failed'

    client.patch(f"/api/admin/agents/{agent_id}", json={"is_available": True}, headers=auth(admin_token))
    res = client.post(f"/api/admin/orders/{order_id}/auto-assign", headers=auth(admin_token))

    assert res.status_code == 200
    assert res.json["assigned"] is True
    assert res.json["agent_id"] == agent_id
    assert res.json["order"]["status"] == "picked_up"

    detail = client.get(f"/api/orders/{order_id}", headers=auth(customer_token)).json
    assert detail["reschedule_requests"][0]["new_agent_id"] == agent_id


def test_auto_assign_retry_still_returns_false_when_nobody_available(
    client, admin_token, customer_token, seed_pricing_data,
):
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    client.patch(f"/api/admin/agents/{agent_id}", json={"is_available": False}, headers=auth(admin_token))

    res = client.post(f"/api/admin/orders/{order_id}/auto-assign", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json["assigned"] is False

    detail = client.get(f"/api/orders/{order_id}", headers=auth(customer_token)).json
    assert detail["status_history"][-1]["status"] == "failed"


def test_auto_assign_retry_on_failed_order_clears_stale_agent_when_nobody_available(
    client, admin_token, customer_token, seed_pricing_data,
):
    """Same staleness bug as reschedule_order()'s no-agent-available branch,
    reached without the customer ever calling /reschedule: admin retries
    auto-assign directly on a 'failed' order, still nobody free.
    assigned_agent_id must not keep pointing at the agent who failed the
    delivery -- that agent is not currently holding this order."""
    order_id, agent_id, _agent_token = make_failed_order(client, admin_token, customer_token)
    client.patch(f"/api/admin/agents/{agent_id}", json={"is_available": False}, headers=auth(admin_token))

    res = client.post(f"/api/admin/orders/{order_id}/auto-assign", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json["assigned"] is False
    assert res.json["order"]["assigned_agent_id"] is None

    detail = client.get(f"/api/orders/{order_id}", headers=auth(customer_token)).json
    assert detail["assigned_agent_id"] is None
    assert detail["status"] == "failed"
    # clearing the stale pointer isn't itself a lifecycle event -- no new
    # history row, same invariant phase 4/5's assignment functions already
    # guarantee for routine (re-)assignment.
    assert [h["status"] for h in detail["status_history"]] == [
        "created", "picked_up", "in_transit", "out_for_delivery", "failed",
    ]
