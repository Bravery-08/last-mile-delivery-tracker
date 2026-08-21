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


# ---- quote -------------------------------------------------------------

def test_quote_returns_breakdown_and_does_not_persist(app, client, customer_token, seed_pricing_data):
    res = client.post("/api/orders/quote", json=VALID_PAYLOAD, headers=auth(customer_token))
    assert res.status_code == 200
    # 30x20x15/5000 = 1.8 volumetric, actual 2kg wins -> billed 2.
    # B2C intra: base 30 + 2*8 = 46. COD flat 15. Total 61.
    assert res.json["zone_relation"] == "intra"
    assert res.json["billed_weight_kg"] == 2
    assert res.json["base_charge"] == 46
    assert res.json["cod_surcharge"] == 15
    assert res.json["total_charge"] == 61

    with app.app_context():
        from app.models import Order
        assert Order.query.count() == 0


def test_quote_percentage_cod_inter_zone(client, customer_token, seed_pricing_data):
    payload = {
        **VALID_PAYLOAD,
        "order_type": "B2B",
        "drop_area_code": "600010",  # South -> inter-zone
        "length_cm": 40, "breadth_cm": 30, "height_cm": 20, "actual_weight_kg": 5,
    }
    res = client.post("/api/orders/quote", json=payload, headers=auth(customer_token))
    assert res.status_code == 200
    # volumetric 40*30*20/5000 = 4.8, actual 5kg wins -> billed 5.
    # B2B inter: base 70 + 5*9 = 115. COD 2% of 115 = 2.3. Total 117.3.
    assert res.json["zone_relation"] == "inter"
    assert res.json["base_charge"] == 115
    assert res.json["cod_surcharge"] == 2.3
    assert res.json["total_charge"] == 117.3


def test_quote_prepaid_skips_cod_surcharge(client, customer_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "payment_type": "prepaid"}
    res = client.post("/api/orders/quote", json=payload, headers=auth(customer_token))
    assert res.status_code == 200
    assert res.json["cod_surcharge"] == 0
    assert res.json["total_charge"] == res.json["base_charge"]


def test_quote_allows_admin_too(client, admin_token, seed_pricing_data):
    res = client.post("/api/orders/quote", json=VALID_PAYLOAD, headers=auth(admin_token))
    assert res.status_code == 200


def test_quote_requires_auth(client, seed_pricing_data):
    res = client.post("/api/orders/quote", json=VALID_PAYLOAD)
    assert res.status_code == 401


def test_quote_missing_field_rejected(client, customer_token, seed_pricing_data):
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "actual_weight_kg"}
    res = client.post("/api/orders/quote", json=payload, headers=auth(customer_token))
    assert res.status_code == 422
    assert "actual_weight_kg" in res.json["error"]


def test_quote_invalid_order_type_rejected(client, customer_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "order_type": "XYZ"}
    res = client.post("/api/orders/quote", json=payload, headers=auth(customer_token))
    assert res.status_code == 422


def test_quote_non_positive_weight_rejected(client, customer_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "actual_weight_kg": 0}
    res = client.post("/api/orders/quote", json=payload, headers=auth(customer_token))
    assert res.status_code == 422


def test_quote_unmapped_pickup_area_rejected(client, customer_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "pickup_area_code": "999999"}
    res = client.post("/api/orders/quote", json=payload, headers=auth(customer_token))
    assert res.status_code == 422
    assert "pickup_area_code" in res.json["error"]


def test_quote_unmapped_drop_area_rejected(client, customer_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "drop_area_code": "999999"}
    res = client.post("/api/orders/quote", json=payload, headers=auth(customer_token))
    assert res.status_code == 422
    assert "drop_area_code" in res.json["error"]


def test_quote_missing_rate_card_returns_500(app, client, customer_token):
    # Zones/areas exist, but no rate card has been configured for this
    # combination yet (seed_pricing_data deliberately not used here).
    from app.extensions import db
    from app.models import Zone, ZoneArea

    with app.app_context():
        zone = Zone(name="North")
        db.session.add(zone)
        db.session.flush()
        db.session.add_all([
            ZoneArea(zone_id=zone.id, area_code="600001"),
            ZoneArea(zone_id=zone.id, area_code="600002"),
        ])
        db.session.commit()

    res = client.post("/api/orders/quote", json=VALID_PAYLOAD, headers=auth(customer_token))
    assert res.status_code == 500
    assert "rate card" in res.json["error"]


# ---- confirm -------------------------------------------------------------

def test_confirm_persists_order_matching_quote(app, client, customer_token, seed_pricing_data):
    quote_res = client.post("/api/orders/quote", json=VALID_PAYLOAD, headers=auth(customer_token))
    confirm_res = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))

    assert confirm_res.status_code == 201
    body = confirm_res.json
    assert body["status"] == "created"
    assert body["assigned_agent_id"] is None
    assert body["total_charge"] == quote_res.json["total_charge"] == 61
    assert body["pickup_zone_id"] == body["drop_zone_id"]  # intra, per the payload

    with app.app_context():
        from app.models import Order
        assert Order.query.count() == 1


def test_confirm_ignores_client_sent_price(client, customer_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "total_charge": 1, "base_charge": 1, "cod_surcharge": 0}
    res = client.post("/api/orders", json=payload, headers=auth(customer_token))
    assert res.status_code == 201
    assert res.json["total_charge"] == 61  # server-computed, not the spoofed 1


def test_confirm_requires_customer_role(client, admin_token, seed_pricing_data):
    res = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(admin_token))
    assert res.status_code == 403


def test_confirm_unmapped_area_rejected_and_nothing_persisted(app, client, customer_token, seed_pricing_data):
    payload = {**VALID_PAYLOAD, "drop_area_code": "999999"}
    res = client.post("/api/orders", json=payload, headers=auth(customer_token))
    assert res.status_code == 422

    with app.app_context():
        from app.models import Order
        assert Order.query.count() == 0


# ---- list / detail ---------------------------------------------------------

def test_list_orders_returns_only_own_orders(client, customer_token, seed_pricing_data):
    client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token))

    client.post(
        "/api/auth/register",
        json={"name": "Other", "email": "other@example.com", "password": "password123"},
    )
    other_token = client.post(
        "/api/auth/login", json={"email": "other@example.com", "password": "password123"}
    ).json["access_token"]

    res = client.get("/api/orders", headers=auth(other_token))
    assert res.status_code == 200
    assert res.json == []

    res = client.get("/api/orders", headers=auth(customer_token))
    assert res.status_code == 200
    assert len(res.json) == 1


def test_get_order_detail(client, customer_token, seed_pricing_data):
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]
    res = client.get(f"/api/orders/{order_id}", headers=auth(customer_token))
    assert res.status_code == 200
    assert res.json["id"] == order_id


def test_get_order_detail_not_found_for_other_customer(client, customer_token, seed_pricing_data):
    order_id = client.post("/api/orders", json=VALID_PAYLOAD, headers=auth(customer_token)).json["id"]

    client.post(
        "/api/auth/register",
        json={"name": "Other", "email": "other2@example.com", "password": "password123"},
    )
    other_token = client.post(
        "/api/auth/login", json={"email": "other2@example.com", "password": "password123"}
    ).json["access_token"]

    res = client.get(f"/api/orders/{order_id}", headers=auth(other_token))
    assert res.status_code == 404


def test_orders_require_auth(client):
    assert client.get("/api/orders").status_code == 401
    assert client.post("/api/orders", json=VALID_PAYLOAD).status_code == 401
