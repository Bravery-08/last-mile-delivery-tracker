import os
from datetime import timedelta


class BaseConfig:
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-secret-change-me")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)
    # Phase 8: allowed frontend origin(s) for CORS -- comma-separated if you
    # need more than one (e.g. a Vercel preview URL alongside the production
    # domain). Defaults to Vite's default dev port so `npm run dev` talks to
    # a locally-run API with zero config.
    CORS_ORIGINS = [
        o.strip() for o in os.environ.get("FRONTEND_URL", "http://localhost:5173").split(",") if o.strip()
    ]


class DevelopmentConfig(BaseConfig):
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///dev.db")
    DEBUG = True
    REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")


class TestingConfig(BaseConfig):
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    TESTING = True
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-secret-change-me")
    REDIS_URL = "redis://localhost:6379/0"
    # Phase 7: the test suite never runs a real Celery worker or Redis --
    # eager mode executes notify() synchronously, in-process, the instant
    # notify.delay() is called, so tests can assert on what it writes to the
    # notifications table without either running. See app/__init__.py.
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True


class ProductionConfig(BaseConfig):
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    DEBUG = False
    REDIS_URL = os.environ.get("REDIS_URL")
    # Render's free (Hobby) plan only allows Web Services, Postgres, and Key
    # Value -- Background Workers need at least the paid Starter tier. With
    # no separate worker process to consume the queue, notify.delay() would
    # just pile up in Redis forever and no notification would ever send.
    #
    # Setting CELERY_TASK_ALWAYS_EAGER=true runs notify() synchronously, in
    # the same web-service request that triggered it, instead of dispatching
    # to a worker -- the exact same code path TestingConfig below already
    # exercises across the whole test suite. The trade-off: a status-update
    # or order-confirm request now also waits on the email/SMS send before
    # responding, which is the coupling the original phase-7 design (see the
    # system design write-up) deliberately queued around. That's a
    # reasonable trade for $0/month; unset this env var (and deploy a real
    # worker service) once you're on a paid plan and want it decoupled again.
    CELERY_TASK_ALWAYS_EAGER = os.environ.get("CELERY_TASK_ALWAYS_EAGER", "false").lower() == "true"
    CELERY_TASK_EAGER_PROPAGATES = CELERY_TASK_ALWAYS_EAGER


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
