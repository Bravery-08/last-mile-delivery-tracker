from flask import Flask
from flask_cors import CORS

from app.config import config_by_name
from app.extensions import db, migrate, jwt, bcrypt, celery


class _FlaskContextTask(celery.Task):
    """Wraps every task run in an app context for whichever Flask app is
    currently on celery.flask_app -- looked up at *call* time, not closed
    over at class-definition time.

    That matters because @celery.task (in app/notifications/tasks.py) only
    ever runs once per process -- Python caches the module after its first
    import -- but create_app() runs once per *test* (see conftest.py's
    `app` fixture), each with a brand-new Flask app. If this class closed
    over a specific `app` variable instead, every test after the first
    would run notify() inside test #1's already-torn-down app context.
    celery.flask_app gets reassigned on every create_app() call instead, so
    each test's tasks always run against that test's own app.
    """

    def __call__(self, *args, **kwargs):
        with celery.flask_app.app_context():
            return self.run(*args, **kwargs)


def create_app(env_name="development"):
    app = Flask(__name__)
    app.config.from_object(config_by_name[env_name])

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    bcrypt.init_app(app)

    # Phase 8: the Vue frontend runs on its own origin (Vite dev server in
    # development, a separate Vercel domain in production), so every /api/*
    # response needs CORS headers or the browser blocks the response before
    # the frontend ever sees it. Scoped to /api/* only (not the whole app --
    # there's nothing else to protect here, but no reason to widen it) and to
    # CORS_ORIGINS from config (see app/config.py), not "*" -- credentials-free
    # requests would work with a wildcard, but keeping it to a real allowlist
    # means adding Authorization-header auth later never requires touching
    # this line.
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    # Phase 7: configure Celery before anything below has a chance to import
    # app.notifications.tasks -- app.orders.status does, transitively, via
    # the blueprint imports just below it. @celery.task binds to whatever
    # celery.Task is at decoration time, so this has to run first, or the
    # notify task registers without the Flask-app-context wrapper at all.
    celery.conf.update(
        broker_url=app.config["REDIS_URL"],
        result_backend=app.config["REDIS_URL"],
        task_always_eager=app.config.get("CELERY_TASK_ALWAYS_EAGER", False),
        task_eager_propagates=app.config.get("CELERY_TASK_EAGER_PROPAGATES", False),
    )
    celery.Task = _FlaskContextTask
    celery.flask_app = app  # _FlaskContextTask reads this per-call -- see its docstring

    # Import models so they register on db.metadata before migrations/create_all run.
    from app import models  # noqa: F401

    # Phase 7: registers @celery.task(notify) against the now-configured
    # celery app. Needed here explicitly (not just via app.orders.status's
    # own import of it) because the worker process (celery_worker.py) calls
    # create_app() but never calls a route that would trigger that import --
    # without this line the worker boots with an empty task registry.
    from app.notifications import tasks  # noqa: F401

    from app.auth.routes import auth_bp
    from app.admin.routes import admin_bp
    from app.admin import (  # noqa: F401 -- each import registers routes on admin_bp
        zones, rate_cards, cod_config,
        orders as admin_orders, agents as admin_agents,
        customers as admin_customers,  # phase 8: customer picker for create-order-for-customer
    )
    from app.orders.routes import orders_bp
    from app.agent.routes import agent_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    app.register_blueprint(orders_bp, url_prefix="/api/orders")
    app.register_blueprint(agent_bp, url_prefix="/api/agent")

    # Phase 9: Render/Railway (and most PaaS targets) poll a health-check path
    # to decide whether a freshly-deployed instance is actually ready before
    # routing traffic to it, and to catch a still-running-but-broken instance
    # later. Deliberately outside /api -- it's an infra concern, not part of
    # the application API, so it isn't behind CORS or subject to /api/*
    # error-shape conventions. Checks real DB connectivity (not just "the
    # process is alive") since a misconfigured DATABASE_URL after a deploy is
    # exactly the kind of failure this needs to surface -- see the
    # implementation plan's "Deploy" section and backend/README.md's
    # "Deploying" section for how this gets wired into each platform.
    from sqlalchemy import text

    @app.route("/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))
            return {"status": "ok"}, 200
        except Exception as e:
            app.logger.exception(e)
            return {"status": "error", "detail": "database unreachable"}, 503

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
