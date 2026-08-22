def auth(token):
    return {"Authorization": f"Bearer {token}"}


VALID_PAYLOAD = {
    "order_type": "B2C",
    "payment_type": "cod",
    "pickup_address": "12 Anna Salai, Chennai",
    "pickup_area_code": "600001",  # North, per seed_pricing_data
    "drop_address": "45 Gandhi Rd, Chennai",
    "drop_area_code": "600002",  # also North -> intra-zone
    "length_cm": 30,
    "breadth_cm": 20,
    "height_cm": 15,
    "actual_weight_kg": 2,
}


def register_customer(client, email="cust@example.com"):
    res = client.post(
        "/api/auth/register", json={"name": "Cust", "email": email, "password": "password123"}
    )
    return res.json["id"]


def create_agent(client, admin_token, email, zone_id=None, is_available=True):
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
    return agent_id


def get_zone_id(client, admin_token, name):
    res = client.get("/api/admin/zones", headers=auth(admin_token))
    return next(z["id"] for z in res.json if z["name"] == name)


# ---- auto-assign wiring into order confirmation ----------------------------

def test_confirm_order_auto_assigns_available_agent(client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent_id = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id)

    res = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))
    assert res.status_code == 201
    assert res.json["assigned_agent_id"] == agent_id


def test_confirm_order_unassigned_when_no_agent_available(client, customer_token, seed_pricing_data):
    res = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))
    assert res.status_code == 201
    assert res.json["assigned_agent_id"] is None


def test_auto_assign_respects_zone(client, admin_token, customer_token, seed_pricing_data):
    south_id = get_zone_id(client, admin_token, "South")
    create_agent(client, admin_token, "agent_south@example.com", zone_id=south_id)

    # VALID_PAYLOAD's pickup is North -- the South agent must not be picked.
    res = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))
    assert res.json["assigned_agent_id"] is None


def test_auto_assign_respects_availability(client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    create_agent(client, admin_token, "agent1@example.com", zone_id=north_id, is_available=False)

    res = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))
    assert res.json["assigned_agent_id"] is None


def test_admin_created_order_also_auto_assigns(client, admin_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent_id = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id)
    customer_id = register_customer(client)

    res = client.post(
        "/api/admin/orders", json={**VALID_PAYLOAD, "customer_id": customer_id}, headers=auth(admin_token)
    )
    assert res.status_code == 201
    assert res.json["assigned_agent_id"] == agent_id


# ---- round robin -------------------------------------------------------------

def test_round_robin_cycles_through_available_agents(client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent1 = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id)
    agent2 = create_agent(client, admin_token, "agent2@example.com", zone_id=north_id)
    first, second = sorted([agent1, agent2])  # tiebreak among never-assigned agents is lowest user_id

    order1 = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    order2 = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    order3 = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json

    assert order1["assigned_agent_id"] == first
    assert order2["assigned_agent_id"] == second
    assert order3["assigned_agent_id"] == first  # cycles back once both have been used


def test_round_robin_skips_unavailable_agent(client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent1 = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id, is_available=True)
    create_agent(client, admin_token, "agent2@example.com", zone_id=north_id, is_available=False)

    order1 = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    order2 = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json

    assert order1["assigned_agent_id"] == agent1
    assert order2["assigned_agent_id"] == agent1  # only eligible agent, picked again


# ---- manual assignment -------------------------------------------------------

def test_manual_assign_overrides_auto_assignment(client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent1 = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id)
    agent2 = create_agent(client, admin_token, "agent2@example.com", zone_id=north_id)

    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    other = agent2 if order["assigned_agent_id"] == agent1 else agent1

    res = client.patch(
        f"/api/admin/orders/{order['id']}/assign", json={"agent_id": other}, headers=auth(admin_token)
    )
    assert res.status_code == 200
    assert res.json["order"]["assigned_agent_id"] == other
    assert res.json["warnings"] == []


def test_manual_assign_warns_on_unavailable_agent(client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent_id = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id, is_available=False)

    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    assert order["assigned_agent_id"] is None  # nobody auto-assignable yet

    res = client.patch(
        f"/api/admin/orders/{order['id']}/assign", json={"agent_id": agent_id}, headers=auth(admin_token)
    )
    assert res.status_code == 200
    assert res.json["order"]["assigned_agent_id"] == agent_id
    assert any("unavailable" in w for w in res.json["warnings"])


def test_manual_assign_warns_on_cross_zone_agent(client, admin_token, customer_token, seed_pricing_data):
    south_id = get_zone_id(client, admin_token, "South")
    agent_id = create_agent(client, admin_token, "agent_south@example.com", zone_id=south_id)

    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json  # pickup is North

    res = client.patch(
        f"/api/admin/orders/{order['id']}/assign", json={"agent_id": agent_id}, headers=auth(admin_token)
    )
    assert res.status_code == 200
    assert any("zone" in w for w in res.json["warnings"])


def test_manual_assign_unknown_agent_rejected(client, admin_token, customer_token, seed_pricing_data):
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    res = client.patch(
        f"/api/admin/orders/{order['id']}/assign", json={"agent_id": 999999}, headers=auth(admin_token)
    )
    assert res.status_code == 422


def test_manual_assign_missing_agent_id_rejected(client, admin_token, customer_token, seed_pricing_data):
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    res = client.patch(f"/api/admin/orders/{order['id']}/assign", json={}, headers=auth(admin_token))
    assert res.status_code == 422


def test_manual_assign_order_not_found(client, admin_token):
    res = client.patch("/api/admin/orders/999999/assign", json={"agent_id": 1}, headers=auth(admin_token))
    assert res.status_code == 404


def test_manual_assign_requires_admin_role(client, customer_token, seed_pricing_data):
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    res = client.patch(
        f"/api/admin/orders/{order['id']}/assign", json={"agent_id": 1}, headers=auth(customer_token)
    )
    assert res.status_code == 403


# ---- explicit auto-assign retry endpoint ------------------------------------

def test_retry_auto_assign_assigns_once_agent_available(client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent_id = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id, is_available=False)

    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    assert order["assigned_agent_id"] is None

    client.patch(f"/api/admin/agents/{agent_id}", json={"is_available": True}, headers=auth(admin_token))
    res = client.post(f"/api/admin/orders/{order['id']}/auto-assign", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json["assigned"] is True
    assert res.json["agent_id"] == agent_id


def test_retry_auto_assign_no_candidates_is_not_an_error(client, admin_token, customer_token, seed_pricing_data):
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    res = client.post(f"/api/admin/orders/{order['id']}/auto-assign", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json["assigned"] is False


def test_retry_auto_assign_rejects_delivered_order(app, client, admin_token, customer_token, seed_pricing_data):
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json

    with app.app_context():
        from app.extensions import db
        from app.models import Order
        from app.models.enums import OrderStatusEnum
        db_order = db.session.get(Order, order["id"])
        db_order.status = OrderStatusEnum.delivered
        db.session.commit()

    res = client.post(f"/api/admin/orders/{order['id']}/auto-assign", headers=auth(admin_token))
    assert res.status_code == 409


def test_retry_auto_assign_order_not_found(client, admin_token):
    res = client.post("/api/admin/orders/999999/auto-assign", headers=auth(admin_token))
    assert res.status_code == 404


def test_retry_auto_assign_requires_admin_role(client, customer_token, seed_pricing_data):
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    res = client.post(f"/api/admin/orders/{order['id']}/auto-assign", headers=auth(customer_token))
    assert res.status_code == 403


# ---- assignment never touches order_status_history --------------------------

def test_assignment_never_writes_status_history(app, client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent1 = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id)
    agent2 = create_agent(client, admin_token, "agent2@example.com", zone_id=north_id)

    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json  # auto-assign fires
    # As of phase 5, order confirmation itself writes one 'created' history row --
    # that's this test's baseline, not something assignment added. Assignment
    # (auto- or manual-) must not add anything beyond it.
    with app.app_context():
        from app.models import OrderStatusHistory
        count_after_create_and_auto_assign = OrderStatusHistory.query.count()
        assert count_after_create_and_auto_assign == 1

    other = agent2 if order["assigned_agent_id"] == agent1 else agent1
    client.patch(
        f"/api/admin/orders/{order['id']}/assign", json={"agent_id": other}, headers=auth(admin_token)
    )  # manual reassign fires

    with app.app_context():
        from app.models import OrderStatusHistory
        assert OrderStatusHistory.query.count() == count_after_create_and_auto_assign
