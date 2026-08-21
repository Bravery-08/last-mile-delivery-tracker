def auth(token):
    return {"Authorization": f"Bearer {token}"}


def seed_pricing(app):
    result = app.test_cli_runner().invoke(args=["seed-pricing"])
    assert result.exit_code == 0, result.output


def test_seed_pricing_creates_two_cod_rows(app, client, admin_token):
    seed_pricing(app)
    res = client.get("/api/admin/cod-surcharge", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 2
    assert {row["order_type"] for row in res.json} == {"B2B", "B2C"}


def test_update_cod_config_flat(app, client, admin_token):
    seed_pricing(app)
    res = client.put(
        "/api/admin/cod-surcharge/B2C",
        json={"surcharge_type": "flat", "value": 25},
        headers=auth(admin_token),
    )
    assert res.status_code == 200
    assert res.json["value"] == 25
    assert res.json["surcharge_type"] == "flat"


def test_update_cod_config_percentage(app, client, admin_token):
    seed_pricing(app)
    res = client.put(
        "/api/admin/cod-surcharge/B2B",
        json={"surcharge_type": "percentage", "value": 2.5},
        headers=auth(admin_token),
    )
    assert res.status_code == 200
    assert res.json["value"] == 2.5


def test_percentage_over_100_rejected(app, client, admin_token):
    seed_pricing(app)
    res = client.put(
        "/api/admin/cod-surcharge/B2C",
        json={"surcharge_type": "percentage", "value": 150},
        headers=auth(admin_token),
    )
    assert res.status_code == 422


def test_invalid_surcharge_type_rejected(app, client, admin_token):
    seed_pricing(app)
    res = client.put(
        "/api/admin/cod-surcharge/B2C",
        json={"surcharge_type": "bogus", "value": 10},
        headers=auth(admin_token),
    )
    assert res.status_code == 422


def test_invalid_order_type_rejected(app, client, admin_token):
    seed_pricing(app)
    res = client.put(
        "/api/admin/cod-surcharge/XYZ",
        json={"surcharge_type": "flat", "value": 10},
        headers=auth(admin_token),
    )
    assert res.status_code == 422


def test_cod_config_requires_admin_role(client):
    res = client.get("/api/admin/cod-surcharge")
    assert res.status_code == 401
