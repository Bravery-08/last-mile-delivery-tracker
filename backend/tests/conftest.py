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


@pytest.fixture()
def customer_token(client):
    client.post(
        "/api/auth/register",
        json={"name": "Customer", "email": "customer@example.com", "password": "password123", "phone": "9000000000"},
    )
    res = client.post("/api/auth/login", json={"email": "customer@example.com", "password": "password123"})
    return res.json["access_token"]


@pytest.fixture()
def seed_pricing_data(app):
    """Zones/areas/rate-cards/COD-config with real (non-zero) values, for
    order pricing tests -- deliberately separate from `flask seed-pricing`,
    which intentionally seeds zeroed placeholders for real deployments.
    """
    from app.extensions import db
    from app.models import Zone, ZoneArea, RateCard, CODSurchargeConfig
    from app.models.enums import OrderTypeEnum, ZoneRelationEnum, SurchargeTypeEnum

    with app.app_context():
        north = Zone(name="North")
        south = Zone(name="South")
        db.session.add_all([north, south])
        db.session.flush()

        db.session.add_all([
            ZoneArea(zone_id=north.id, area_code="600001"),
            ZoneArea(zone_id=north.id, area_code="600002"),
            ZoneArea(zone_id=south.id, area_code="600010"),
        ])
        db.session.add_all([
            RateCard(order_type=OrderTypeEnum.B2C, zone_relation=ZoneRelationEnum.intra,
                      base_charge=30, rate_per_kg=8),
            RateCard(order_type=OrderTypeEnum.B2C, zone_relation=ZoneRelationEnum.inter,
                      base_charge=50, rate_per_kg=10),
            RateCard(order_type=OrderTypeEnum.B2B, zone_relation=ZoneRelationEnum.intra,
                      base_charge=40, rate_per_kg=6),
            RateCard(order_type=OrderTypeEnum.B2B, zone_relation=ZoneRelationEnum.inter,
                      base_charge=70, rate_per_kg=9),
        ])
        db.session.add_all([
            CODSurchargeConfig(order_type=OrderTypeEnum.B2C, surcharge_type=SurchargeTypeEnum.flat, value=15),
            CODSurchargeConfig(order_type=OrderTypeEnum.B2B, surcharge_type=SurchargeTypeEnum.percentage, value=2),
        ])
        db.session.commit()
