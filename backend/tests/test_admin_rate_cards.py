def auth(token):
    return {"Authorization": f"Bearer {token}"}


def seed_pricing(app):
    result = app.test_cli_runner().invoke(args=["seed-pricing"])
    assert result.exit_code == 0, result.output
    return result


def test_seed_pricing_creates_four_rate_cards(app, client, admin_token):
    seed_pricing(app)
    res = client.get("/api/admin/rate-cards", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 4
    combos = {(c["order_type"], c["zone_relation"]) for c in res.json}
    assert combos == {("B2B", "intra"), ("B2B", "inter"), ("B2C", "intra"), ("B2C", "inter")}


def test_seed_pricing_is_idempotent(app, client, admin_token):
    seed_pricing(app)
    client.put(
        f"/api/admin/rate-cards/{client.get('/api/admin/rate-cards', headers=auth(admin_token)).json[0]['id']}",
        json={"base_charge": 40, "rate_per_kg": 8},
        headers=auth(admin_token),
    )
    seed_pricing(app)  # re-run -- should not reset the value just set
    res = client.get("/api/admin/rate-cards", headers=auth(admin_token))
    assert any(c["base_charge"] == 40 for c in res.json)
    assert len(res.json) == 4


def test_update_rate_card(app, client, admin_token):
    seed_pricing(app)
    cards = client.get("/api/admin/rate-cards", headers=auth(admin_token)).json
    target = cards[0]

    res = client.put(
        f"/api/admin/rate-cards/{target['id']}",
        json={"base_charge": 40, "rate_per_kg": 8},
        headers=auth(admin_token),
    )
    assert res.status_code == 200
    assert res.json["base_charge"] == 40
    assert res.json["rate_per_kg"] == 8
    assert res.json["order_type"] == target["order_type"]  # identity fields unchanged

    res = client.get("/api/admin/rate-cards", headers=auth(admin_token))
    untouched = [c for c in res.json if c["id"] != target["id"]]
    assert all(c["base_charge"] == 0 for c in untouched)


def test_negative_charge_rejected(app, client, admin_token):
    seed_pricing(app)
    cards = client.get("/api/admin/rate-cards", headers=auth(admin_token)).json

    res = client.put(
        f"/api/admin/rate-cards/{cards[0]['id']}",
        json={"base_charge": -5, "rate_per_kg": 8},
        headers=auth(admin_token),
    )
    assert res.status_code == 422


def test_missing_field_rejected(app, client, admin_token):
    seed_pricing(app)
    cards = client.get("/api/admin/rate-cards", headers=auth(admin_token)).json

    res = client.put(
        f"/api/admin/rate-cards/{cards[0]['id']}",
        json={"base_charge": 40},
        headers=auth(admin_token),
    )
    assert res.status_code == 422


def test_update_nonexistent_rate_card(client, admin_token):
    res = client.put(
        "/api/admin/rate-cards/9999",
        json={"base_charge": 10, "rate_per_kg": 5},
        headers=auth(admin_token),
    )
    assert res.status_code == 404


def test_rate_cards_require_admin_role(client):
    res = client.get("/api/admin/rate-cards")
    assert res.status_code == 401
