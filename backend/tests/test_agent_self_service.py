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


# ---- GET /api/agent/orders --------------------------------------------------

def test_agent_sees_only_own_assigned_orders(client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent1_id, agent1_token = create_agent_and_login(client, admin_token, "agent1@example.com", zone_id=north_id)
    _agent2_id, agent2_token = create_agent_and_login(client, admin_token, "agent2@example.com", zone_id=north_id)

    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    assert order["assigned_agent_id"] == agent1_id  # only agent1 was available first

    res = client.get("/api/agent/orders", headers=auth(agent1_token))
    assert res.status_code == 200
    assert len(res.json) == 1
    assert res.json[0]["id"] == order["id"]

    res = client.get("/api/agent/orders", headers=auth(agent2_token))
    assert res.status_code == 200
    assert res.json == []


def test_agent_orders_default_excludes_delivered_and_failed(app, client, admin_token, customer_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    _agent_id, agent_token = create_agent_and_login(client, admin_token, "agent1@example.com", zone_id=north_id)

    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json

    with app.app_context():
        from app.extensions import db
        from app.models import Order
        from app.models.enums import OrderStatusEnum
        db_order = db.session.get(Order, order["id"])
        db_order.status = OrderStatusEnum.delivered
        db.session.commit()

    res = client.get("/api/agent/orders", headers=auth(agent_token))
    assert res.json == []

    res = client.get("/api/agent/orders?status=all", headers=auth(agent_token))
    assert len(res.json) == 1


def test_agent_orders_requires_agent_role(client, customer_token):
    res = client.get("/api/agent/orders", headers=auth(customer_token))
    assert res.status_code == 403


def test_agent_orders_requires_auth(client):
    res = client.get("/api/agent/orders")
    assert res.status_code == 401


# ---- PATCH /api/agent/availability ------------------------------------------

def test_agent_toggles_own_availability(client, admin_token):
    _agent_id, agent_token = create_agent_and_login(
        client, admin_token, "agent1@example.com", is_available=False
    )

    res = client.patch("/api/agent/availability", json={"is_available": True}, headers=auth(agent_token))
    assert res.status_code == 200
    assert res.json["is_available"] is True

    res = client.get("/api/admin/agents?is_available=true", headers=auth(admin_token))
    assert len(res.json) == 1


def test_agent_updates_own_location(client, admin_token):
    _agent_id, agent_token = create_agent_and_login(client, admin_token, "agent1@example.com")

    res = client.patch(
        "/api/agent/availability",
        json={"is_available": True, "current_lat": 13.05, "current_lng": 80.25},
        headers=auth(agent_token),
    )
    assert res.status_code == 200
    assert res.json["current_lat"] == 13.05
    assert res.json["current_lng"] == 80.25


def test_agent_availability_requires_agent_role(client, customer_token):
    res = client.patch("/api/agent/availability", json={"is_available": True}, headers=auth(customer_token))
    assert res.status_code == 403


def test_agent_availability_requires_auth(client):
    res = client.patch("/api/agent/availability", json={"is_available": True})
    assert res.status_code == 401
