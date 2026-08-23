from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_bcrypt import Bcrypt
from celery import Celery

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()
bcrypt = Bcrypt()

# Phase 7: no app dependency here on purpose, same lazy-init pattern as the
# four extensions above -- broker/backend URL, eager-mode for tests, and the
# Flask-app-context Task wrapper are all configured inside create_app().
# create_app() also sets celery.flask_app on every call (not just once) --
# see app/__init__.py:_FlaskContextTask's docstring for why that has to be
# a live, reassignable attribute rather than baked into the Task class.
celery = Celery(__name__)
