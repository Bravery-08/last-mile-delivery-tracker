def register(client, email="a@example.com", password="password123", name="A"):
    return client.post("/api/auth/register", json={"name": name, "email": email, "password": password})


def login(client, email="a@example.com", password="password123"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_register_creates_customer(client):
    res = register(client)
    assert res.status_code == 201
    assert res.json["role"] == "customer"


def test_duplicate_email_rejected(client):
    register(client)
    res = register(client)
    assert res.status_code == 409


def test_short_password_rejected(client):
    res = client.post("/api/auth/register", json={"name": "A", "email": "x@example.com", "password": "short"})
    assert res.status_code == 422


def test_login_wrong_password(client):
    register(client)
    res = login(client, password="wrongpassword")
    assert res.status_code == 401


def test_login_and_protected_route(client):
    register(client)
    res = login(client)
    token = res.json["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json["email"] == "a@example.com"


def test_me_requires_token(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 401


def test_role_guard_blocks_customer(client):
    register(client)
    token = login(client).json["access_token"]
    res = client.post(
        "/api/admin/users",
        json={"name": "Agent1", "email": "agent1@example.com", "password": "password123", "role": "agent"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403


def test_admin_can_create_agent(client, app):
    from app.extensions import db, bcrypt
    from app.models import User
    from app.models.enums import RoleEnum

    with app.app_context():
        admin = User(
            name="Admin", email="admin@example.com",
            password_hash=bcrypt.generate_password_hash("password123").decode("utf-8"),
            role=RoleEnum.admin,
        )
        db.session.add(admin)
        db.session.commit()

    token = login(client, email="admin@example.com").json["access_token"]
    res = client.post(
        "/api/admin/users",
        json={"name": "Agent1", "email": "agent1@example.com", "password": "password123", "role": "agent"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201

    with app.app_context():
        from app.models import AgentProfile
        agent_user = User.query.filter_by(email="agent1@example.com").first()
        profile = db.session.get(AgentProfile, agent_user.id)
        assert profile is not None
        assert profile.is_available is False
