def auth(token):
    return {"Authorization": f"Bearer {token}"}


def create_agent(client, admin_token, email, zone_id=None, is_available=None):
    res = client.post(
        "/api/admin/users",
        json={"name": email.split("@")[0], "email": email, "password": "password123", "role": "agent"},
        headers=auth(admin_token),
    )
    agent_id = res.json["id"]
    patch = {}
    if zone_id is not None:
        patch["zone_id"] = zone_id
    if is_available is not None:
        patch["is_available"] = is_available
    if patch:
        client.patch(f"/api/admin/agents/{agent_id}", json=patch, headers=auth(admin_token))
    return agent_id


def get_zone_id(client, admin_token, name):
    res = client.get("/api/admin/zones", headers=auth(admin_token))
    return next(z["id"] for z in res.json if z["name"] == name)


# ---- GET /api/admin/agents -------------------------------------------------

def test_list_agents(client, admin_token):
    create_agent(client, admin_token, "agent1@example.com")
    create_agent(client, admin_token, "agent2@example.com")

    res = client.get("/api/admin/agents", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 2


def test_list_agents_excludes_non_agent_users(client, admin_token, customer_token):
    create_agent(client, admin_token, "agent1@example.com")
    res = client.get("/api/admin/agents", headers=auth(admin_token))
    # neither the admin itself nor the registered customer should show up
    assert len(res.json) == 1


def test_list_agents_new_agent_has_null_zone_and_is_unavailable(client, admin_token):
    create_agent(client, admin_token, "agent1@example.com")
    res = client.get("/api/admin/agents", headers=auth(admin_token))
    assert res.json[0]["zone_id"] is None
    assert res.json[0]["is_available"] is False


def test_list_agents_filter_by_zone(client, admin_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    south_id = get_zone_id(client, admin_token, "South")
    create_agent(client, admin_token, "agent_n@example.com", zone_id=north_id)
    create_agent(client, admin_token, "agent_s@example.com", zone_id=south_id)

    res = client.get(f"/api/admin/agents?zone_id={north_id}", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 1
    assert res.json[0]["zone_id"] == north_id


def test_list_agents_filter_by_availability(client, admin_token):
    create_agent(client, admin_token, "agent1@example.com", is_available=True)
    create_agent(client, admin_token, "agent2@example.com", is_available=False)

    res = client.get("/api/admin/agents?is_available=true", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 1
    assert res.json[0]["is_available"] is True

    res = client.get("/api/admin/agents?is_available=false", headers=auth(admin_token))
    assert len(res.json) == 1
    assert res.json[0]["is_available"] is False


def test_list_agents_invalid_zone_id_rejected(client, admin_token):
    res = client.get("/api/admin/agents?zone_id=notanumber", headers=auth(admin_token))
    assert res.status_code == 422


def test_list_agents_invalid_is_available_rejected(client, admin_token):
    res = client.get("/api/admin/agents?is_available=maybe", headers=auth(admin_token))
    assert res.status_code == 422


def test_list_agents_requires_admin_role(client, customer_token):
    res = client.get("/api/admin/agents", headers=auth(customer_token))
    assert res.status_code == 403


def test_list_agents_requires_auth(client):
    res = client.get("/api/admin/agents")
    assert res.status_code == 401


# ---- PATCH /api/admin/agents/<id> ------------------------------------------

def test_update_agent_zone(client, admin_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent_id = create_agent(client, admin_token, "agent1@example.com")

    res = client.patch(f"/api/admin/agents/{agent_id}", json={"zone_id": north_id}, headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json["zone_id"] == north_id


def test_update_agent_can_clear_zone(client, admin_token, seed_pricing_data):
    north_id = get_zone_id(client, admin_token, "North")
    agent_id = create_agent(client, admin_token, "agent1@example.com", zone_id=north_id)

    res = client.patch(f"/api/admin/agents/{agent_id}", json={"zone_id": None}, headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json["zone_id"] is None


def test_update_agent_unknown_zone_rejected(client, admin_token):
    agent_id = create_agent(client, admin_token, "agent1@example.com")
    res = client.patch(f"/api/admin/agents/{agent_id}", json={"zone_id": 999999}, headers=auth(admin_token))
    assert res.status_code == 422


def test_admin_forces_agent_unavailable(client, admin_token):
    agent_id = create_agent(client, admin_token, "agent1@example.com", is_available=True)
    res = client.patch(
        f"/api/admin/agents/{agent_id}", json={"is_available": False}, headers=auth(admin_token)
    )
    assert res.status_code == 200
    assert res.json["is_available"] is False


def test_update_agent_not_found(client, admin_token):
    res = client.patch("/api/admin/agents/999999", json={"is_available": True}, headers=auth(admin_token))
    assert res.status_code == 404


def test_update_agent_requires_admin_role(client, customer_token):
    res = client.patch("/api/admin/agents/1", json={"is_available": True}, headers=auth(customer_token))
    assert res.status_code == 403
