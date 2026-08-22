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


def register_and_login_customer(client, email):
    client.post(
        "/api/auth/register",
        json={"name": email.split("@")[0], "email": email, "password": "password123"},
    )
    return client.post(
        "/api/auth/login", json={"email": email, "password": "password123"}
    ).json["access_token"]


def make_assigned_order(client, admin_token, customer_token):
    """Creates one zone, one available agent in it, and one order -- which
    auto_assign() (phase 4) hands straight to that agent. Returns
    (order_id, agent_id, agent_token)."""
    north_id = get_zone_id(client, admin_token, "North")
    agent_id, agent_token = create_agent_and_login(client, admin_token, "agent1@example.com", zone_id=north_id)
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    assert order["assigned_agent_id"] == agent_id
    return order["id"], agent_id, agent_token


# ---- PATCH /api/agent/orders/<id>/status -----------------------------------

def test_agent_walks_order_through_full_lifecycle_to_delivered(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)

    for status in ("picked_up", "in_transit", "out_for_delivery", "delivered"):
        res = client.patch(
            f"/api/agent/orders/{order_id}/status",
            json={"status": status},
            headers=auth(agent_token),
        )
        assert res.status_code == 200, res.json
        assert res.json["order"]["status"] == status


def test_agent_can_route_out_for_delivery_to_failed(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)

    for status in ("picked_up", "in_transit", "out_for_delivery"):
        client.patch(f"/api/agent/orders/{order_id}/status", json={"status": status}, headers=auth(agent_token))

    res = client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "failed", "note": "customer not home"},
        headers=auth(agent_token),
    )
    assert res.status_code == 200
    assert res.json["order"]["status"] == "failed"


def test_agent_cannot_skip_from_created_to_in_transit(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)

    res = client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "in_transit"},
        headers=auth(agent_token),
    )
    assert res.status_code == 409
    assert res.json["current_status"] == "created"
    assert res.json["requested_status"] == "in_transit"


def test_agent_cannot_skip_from_created_to_delivered(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)

    res = client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "delivered"},
        headers=auth(agent_token),
    )
    assert res.status_code == 409


def test_agent_cannot_move_a_delivered_order_further(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    for status in ("picked_up", "in_transit", "out_for_delivery", "delivered"):
        client.patch(f"/api/agent/orders/{order_id}/status", json={"status": status}, headers=auth(agent_token))

    res = client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "in_transit"},
        headers=auth(agent_token),
    )
    assert res.status_code == 409


def test_agent_cannot_revive_a_failed_order_via_this_endpoint(client, admin_token, customer_token, seed_pricing_data):
    """failed -> picked_up is only legal via phase 6's reschedule flow, not
    by an agent PATCHing their own dead order back to life."""
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    for status in ("picked_up", "in_transit", "out_for_delivery", "failed"):
        client.patch(f"/api/agent/orders/{order_id}/status", json={"status": status}, headers=auth(agent_token))

    res = client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "picked_up"},
        headers=auth(agent_token),
    )
    assert res.status_code == 409


def test_agent_cannot_update_order_not_assigned_to_them(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent1_id, _agent1_token = make_assigned_order(client, admin_token, customer_token)
    north_id = get_zone_id(client, admin_token, "North")
    _agent2_id, agent2_token = create_agent_and_login(client, admin_token, "agent2@example.com", zone_id=north_id)

    res = client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "picked_up"},
        headers=auth(agent2_token),
    )
    assert res.status_code == 403


def test_agent_status_update_unknown_order_returns_404(client, admin_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    _agent_id, agent_token = create_agent_and_login(client, admin_token, "agent1@example.com", zone_id=north_id)

    res = client.patch(
        "/api/agent/orders/999999/status",
        json={"status": "picked_up"},
        headers=auth(agent_token),
    )
    assert res.status_code == 404


def test_agent_status_update_requires_agent_role(client, customer_token, admin_token):
    res = client.patch("/api/agent/orders/1/status", json={"status": "picked_up"}, headers=auth(customer_token))
    assert res.status_code == 403

    res = client.patch("/api/agent/orders/1/status", json={"status": "picked_up"}, headers=auth(admin_token))
    assert res.status_code == 403


def test_agent_status_update_requires_auth(client):
    res = client.patch("/api/agent/orders/1/status", json={"status": "picked_up"})
    assert res.status_code == 401


def test_agent_status_update_missing_status_rejected(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    res = client.patch(f"/api/agent/orders/{order_id}/status", json={}, headers=auth(agent_token))
    assert res.status_code == 422


def test_agent_status_update_invalid_status_rejected(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    res = client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "on_the_moon"},
        headers=auth(agent_token),
    )
    assert res.status_code == 422


def test_agent_status_update_note_is_stored(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    client.patch(
        f"/api/agent/orders/{order_id}/status",
        json={"status": "picked_up", "note": "left the warehouse at 9am"},
        headers=auth(agent_token),
    )

    res = client.get(f"/api/orders/{order_id}", headers=auth(agent_token))
    entry = res.json["status_history"][-1]
    assert entry["status"] == "picked_up"
    assert entry["note"] == "left the warehouse at 9am"
    assert entry["changed_by_role"] == "agent"


# ---- PATCH /api/admin/orders/<id>/override-status --------------------------

def test_admin_override_bypasses_state_machine(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_assigned_order(client, admin_token, customer_token)

    res = client.patch(
        f"/api/admin/orders/{order_id}/override-status",
        json={"status": "delivered", "note": "phone-confirmed by customer"},
        headers=auth(admin_token),
    )
    assert res.status_code == 200
    assert res.json["order"]["status"] == "delivered"


def test_admin_override_requires_note(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_assigned_order(client, admin_token, customer_token)

    res = client.patch(
        f"/api/admin/orders/{order_id}/override-status",
        json={"status": "delivered"},
        headers=auth(admin_token),
    )
    assert res.status_code == 422


def test_admin_override_rejects_blank_note(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_assigned_order(client, admin_token, customer_token)

    res = client.patch(
        f"/api/admin/orders/{order_id}/override-status",
        json={"status": "delivered", "note": "   "},
        headers=auth(admin_token),
    )
    assert res.status_code == 422


def test_admin_override_invalid_status_rejected(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_assigned_order(client, admin_token, customer_token)

    res = client.patch(
        f"/api/admin/orders/{order_id}/override-status",
        json={"status": "not_a_real_status", "note": "typo test"},
        headers=auth(admin_token),
    )
    assert res.status_code == 422


def test_admin_override_unknown_order_returns_404(client, admin_token):
    res = client.patch(
        "/api/admin/orders/999999/override-status",
        json={"status": "delivered", "note": "n/a"},
        headers=auth(admin_token),
    )
    assert res.status_code == 404


def test_admin_override_requires_admin_role(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    body = {"status": "delivered", "note": "x"}

    res = client.patch(f"/api/admin/orders/{order_id}/override-status", json=body, headers=auth(customer_token))
    assert res.status_code == 403

    res = client.patch(f"/api/admin/orders/{order_id}/override-status", json=body, headers=auth(agent_token))
    assert res.status_code == 403


def test_admin_override_tags_note_and_records_admin_as_actor(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, _agent_token = make_assigned_order(client, admin_token, customer_token)

    client.patch(
        f"/api/admin/orders/{order_id}/override-status",
        json={"status": "delivered", "note": "manual QA override"},
        headers=auth(admin_token),
    )

    res = client.get(f"/api/orders/{order_id}", headers=auth(admin_token))
    entry = res.json["status_history"][-1]
    assert entry["status"] == "delivered"
    assert entry["changed_by_role"] == "admin"
    assert entry["note"] == "[ADMIN OVERRIDE] manual QA override"


# ---- history log + GET /api/orders/<id> timeline ---------------------------

def test_confirm_writes_initial_created_history_entry(client, customer_token, seed_pricing_data):
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]

    res = client.get(f"/api/orders/{order_id}", headers=auth(customer_token))
    assert res.status_code == 200
    history = res.json["status_history"]
    assert len(history) == 1
    assert history[0]["status"] == "created"
    assert history[0]["changed_by_role"] == "customer"
    assert history[0]["note"] is None


def test_admin_created_order_history_shows_admin_as_actor(client, admin_token, seed_pricing_data):
    customer_id = client.post(
        "/api/auth/register",
        json={"name": "Cust", "email": "cust@example.com", "password": "password123"},
    ).json["id"]
    payload = {**VALID_PAYLOAD, "customer_id": customer_id}
    order_id = client.post("/api/admin/orders", json=payload, headers=auth(admin_token)).json["id"]

    res = client.get(f"/api/orders/{order_id}", headers=auth(admin_token))
    history = res.json["status_history"]
    assert len(history) == 1
    assert history[0]["status"] == "created"
    assert history[0]["changed_by_role"] == "admin"  # the admin acted, not the customer


def test_history_accumulates_in_chronological_order(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    for status in ("picked_up", "in_transit"):
        client.patch(f"/api/agent/orders/{order_id}/status", json={"status": status}, headers=auth(agent_token))

    res = client.get(f"/api/orders/{order_id}", headers=auth(customer_token))
    history = res.json["status_history"]
    assert [h["status"] for h in history] == ["created", "picked_up", "in_transit"]
    # strictly non-decreasing timestamps, in the order returned
    timestamps = [h["created_at"] for h in history]
    assert timestamps == sorted(timestamps)


def test_order_detail_response_still_flat_for_existing_fields(client, customer_token, seed_pricing_data):
    """Regression check: status_history rides along as an extra key, it
    doesn't wrap the existing flat order fields in a nested object."""
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]

    res = client.get(f"/api/orders/{order_id}", headers=auth(customer_token))
    assert res.status_code == 200
    assert res.json["id"] == order_id
    assert res.json["status"] == "created"
    assert "status_history" in res.json


def test_order_detail_visible_to_assigned_agent(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent_id, agent_token = make_assigned_order(client, admin_token, customer_token)
    res = client.get(f"/api/orders/{order_id}", headers=auth(agent_token))
    assert res.status_code == 200
    assert res.json["id"] == order_id


def test_order_detail_not_found_for_a_different_agent(client, admin_token, customer_token, seed_pricing_data):
    order_id, _agent1_id, _agent1_token = make_assigned_order(client, admin_token, customer_token)
    north_id = get_zone_id(client, admin_token, "North")
    _agent2_id, agent2_token = create_agent_and_login(client, admin_token, "agent2@example.com", zone_id=north_id)

    res = client.get(f"/api/orders/{order_id}", headers=auth(agent2_token))
    assert res.status_code == 404


def test_order_detail_visible_to_admin(client, admin_token, customer_token, seed_pricing_data):
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]
    res = client.get(f"/api/orders/{order_id}", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json["id"] == order_id


def test_order_detail_still_404_for_a_different_customer(client, customer_token, seed_pricing_data):
    """Pre-existing phase-3 behaviour, unchanged by phase 5."""
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]
    other_token = register_and_login_customer(client, "other@example.com")

    res = client.get(f"/api/orders/{order_id}", headers=auth(other_token))
    assert res.status_code == 404
