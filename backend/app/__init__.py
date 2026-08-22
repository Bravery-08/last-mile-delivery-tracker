from flask import Flask

from app.config import config_by_name
from app.extensions import db, migrate, jwt, bcrypt


def create_app(env_name="development"):
    app = Flask(__name__)
    app.config.from_object(config_by_name[env_name])

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    bcrypt.init_app(app)

    # Import models so they register on db.metadata before migrations/create_all run.
    from app import models  # noqa: F401

    from app.auth.routes import auth_bp
    from app.admin.routes import admin_bp
    from app.admin import zones, rate_cards, cod_config, orders as admin_orders, agents as admin_agents  # noqa: F401 -- registers routes on admin_bp
    from app.orders.routes import orders_bp
    from app.agent.routes import agent_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    app.register_blueprint(orders_bp, url_prefix="/api/orders")
    app.register_blueprint(agent_bp, url_prefix="/api/agent")

    from app.errors import register_error_handlers
    register_error_handlers(app)

    from app.cli import register_cli
    register_cli(app)

    @app.shell_context_processor
    def make_shell_context():
        from app.models import (
            User, AgentProfile, Zone, ZoneArea, RateCard,
            CODSurchargeConfig, Order, OrderStatusHistory,
            RescheduleRequest, Notification,
        )
        return {
            "db": db, "User": User, "AgentProfile": AgentProfile, "Zone": Zone,
            "ZoneArea": ZoneArea, "RateCard": RateCard, "CODSurchargeConfig": CODSurchargeConfig,
            "Order": Order, "OrderStatusHistory": OrderStatusHistory,
            "RescheduleRequest": RescheduleRequest, "Notification": Notification,
        }

    return app
