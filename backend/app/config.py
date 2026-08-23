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


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
