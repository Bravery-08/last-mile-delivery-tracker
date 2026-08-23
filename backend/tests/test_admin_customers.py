def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register_customer(client, email, name):
    res = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": "password123", "phone": "9000000000"},
    )
    return res.json["id"]


# ---- GET /api/admin/customers ----------------------------------------------

def test_list_customers(client, admin_token):
    register_customer(client, "asha@example.com", "Asha Rao")
    register_customer(client, "vikram@example.com", "Vikram Singh")

    res = client.get("/api/admin/customers", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 2


def test_list_customers_excludes_non_customer_users(client, admin_token):
    # admin_token's own user is role=admin -- shouldn't show up as a customer
    register_customer(client, "asha@example.com", "Asha Rao")
    res = client.get("/api/admin/customers", headers=auth(admin_token))
    assert len(res.json) == 1
    assert res.json[0]["email"] == "asha@example.com"


def test_list_customers_search_matches_name(client, admin_token):
    register_customer(client, "asha@example.com", "Asha Rao")
    register_customer(client, "vikram@example.com", "Vikram Singh")

    res = client.get("/api/admin/customers?search=asha", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 1
    assert res.json[0]["name"] == "Asha Rao"


def test_list_customers_search_matches_email(client, admin_token):
    register_customer(client, "asha@example.com", "Asha Rao")
    register_customer(client, "vikram@example.com", "Vikram Singh")

    res = client.get("/api/admin/customers?search=vikram@example.com", headers=auth(admin_token))
    assert len(res.json) == 1
    assert res.json[0]["email"] == "vikram@example.com"


def test_list_customers_search_is_case_insensitive(client, admin_token):
    register_customer(client, "asha@example.com", "Asha Rao")
    res = client.get("/api/admin/customers?search=ASHA", headers=auth(admin_token))
    assert len(res.json) == 1


def test_list_customers_search_no_match_returns_empty_list(client, admin_token):
    register_customer(client, "asha@example.com", "Asha Rao")
    res = client.get("/api/admin/customers?search=nobody", headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json == []


def test_list_customers_response_shape(client, admin_token):
    register_customer(client, "asha@example.com", "Asha Rao")
    res = client.get("/api/admin/customers", headers=auth(admin_token))
    customer = res.json[0]
    assert set(customer.keys()) == {"id", "name", "email", "phone"}


def test_list_customers_requires_admin_role(client, customer_token):
    res = client.get("/api/admin/customers", headers=auth(customer_token))
    assert res.status_code == 403


def test_list_customers_requires_auth(client):
    res = client.get("/api/admin/customers")
    assert res.status_code == 401
