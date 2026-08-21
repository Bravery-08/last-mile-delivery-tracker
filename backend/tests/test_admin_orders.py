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


def register_customer(client, email="cust@example.com", name="Cust"):
    res = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": "password123"},
    )
    return res.json["id"]


# ---- POST /api/admin/orders (create on behalf of a customer) --------------

def test_admin_creates_order_for_customer(client, admin_token, seed_pricing_data):
    customer_id = register_customer(client)
    payload = {**VALID_PAYLOAD, "customer_id": customer_id}

    res = client.post("/api/admin/orders", json=payload, headers=auth(admin_token))
    assert res.status_code == 201
    assert res.json["customer_id"] == customer_id
    assert res.json["total_charge"] == 61  # same rate-card math as the customer flow
    # created_by is the admin, not the customer -- this is the whole point of
    # the endpoint, and the field that phase 1 added specifically for it.
    assert res.json["created_by"] != customer_id


def test_admin_order_matches_direct_customer_quote(client, admin_token, customer_token, seed_pricing_data):
    # Same payload, same pricing tables -- an admin-created order and a
    # customer-confirmed order must land on the identical total, since both
    # paths call the same price_order().
    customer_id = register_customer(client, email="cust2@example.com")
    admin_created = client.post(
        "/api/admin/orders", json={**VALID_PAYLOAD, "customer_id": customer_id}, headers=auth(admin_token)
    )
    self_created = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))
    assert admin_created.json["total_charge"] == self_created.json["total_charge"] == 61


def test_admin_create_order_missing_customer_id_rejected(client, admin_token, seed_pricing_data):
    res = client.post("/api/admin/orders", json=VALID_PAYLOAD, headers=auth(admin_token))
    assert res.status_code == 422
    assert "customer_id" in res.json["error"]


def test_admin_create_order_nonexistent_customer_rejected(client, admin_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "customer_id": 999999}
    res = client.post("/api/admin/orders", json=payload, headers=auth(admin_token))
    assert res.status_code == 422


def test_admin_create_order_rejects_non_customer_id(client, admin_token, seed_pricing_data):
    # customer_id pointing at the admin's own (non-customer) account should
    # be rejected, not silently accepted.
    res = client.get("/api/auth/me", headers=auth(admin_token))
    admin_id = res.json["id"]

    payload = {**VALID_PAYLOAD, "customer_id": admin_id}
    res = client.post("/api/admin/orders", json=payload, headers=auth(admin_token))
    assert res.status_code == 422


def test_admin_create_order_requires_admin_role(client, customer_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "customer_id": 1}
    res = client.post("/api/admin/orders", json=payload, headers=auth(customer_token))
    assert res.status_code == 403


def test_admin_create_order_still_validates_and_prices_normally(client, admin_token, seed_pricing_data):
    customer_id = register_customer(client, email="cust3@example.com")
    payload = {**VALID_PAYLOAD, "customer_id": customer_id, "drop_area_code": "999999"}
    res = client.post("/api/admin/orders", json=payload, headers=auth(admin_token))
    assert res.status_code == 422  # unmapped area -- same validation as the customer path


# ---- GET /api/admin/orders (list / filter) --------------------------------

def test_admin_lists_orders_across_all_customers(client, admin_token, customer_token, seed_pricing_data):
    client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))

    other_id = register_customer(client, email="other@example.com", name="Other")
    client.post(
        "/api/admin/orders", json={**VALID_PAYLOAD, "customer_id": other_id}, headers=auth(admin_token)
    )

    res = client.get("/api/admin/orders", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 2  # sees both, unlike GET /api/orders which is per-customer


def test_admin_filter_orders_by_status(client, admin_token, customer_token, seed_pricing_data):
    client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))

    res = client.get("/api/admin/orders?status=created", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 1

    res = client.get("/api/admin/orders?status=delivered", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json == []  # nothing reaches this status until phase 5 exists


def test_admin_filter_orders_invalid_status_rejected(client, admin_token, seed_pricing_data):
    res = client.get("/api/admin/orders?status=not_a_real_status", headers=auth(admin_token))
    assert res.status_code == 422


def test_admin_filter_orders_by_zone(client, admin_token, customer_token, seed_pricing_data):
    order = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json
    zone_id = order["pickup_zone_id"]

    res = client.get(f"/api/admin/orders?zone_id={zone_id}", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 1

    res = client.get("/api/admin/orders?zone_id=999999", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json == []


def test_admin_filter_orders_invalid_zone_id_rejected(client, admin_token, seed_pricing_data):
    res = client.get("/api/admin/orders?zone_id=notanumber", headers=auth(admin_token))
    assert res.status_code == 422


def test_admin_filter_orders_by_agent(client, admin_token, customer_token, seed_pricing_data):
    client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))

    # No order has an assigned agent until phase 4 exists.
    res = client.get("/api/admin/orders?agent_id=1", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json == []


def test_admin_list_orders_requires_admin_role(client, customer_token, seed_pricing_data):
    res = client.get("/api/admin/orders", headers=auth(customer_token))
    assert res.status_code == 403


def test_admin_list_orders_requires_auth(client):
    res = client.get("/api/admin/orders")
    assert res.status_code == 401
