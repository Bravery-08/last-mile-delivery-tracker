import pytest
from app import create_app
from app.extensions import db as _db


@pytest.fixture()
def app():
    flask_app = create_app("testing")
    with flask_app.app_context():
        _db.create_all()
        yield flask_app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def admin_token(app, client):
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

    res = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "password123"})
    return res.json["access_token"]
