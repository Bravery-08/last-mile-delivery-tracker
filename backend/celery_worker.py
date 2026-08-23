"""Entrypoint for the Celery worker process (phase 7).

Run with:
    celery -A celery_worker.celery worker --loglevel=info

Mirrors wsgi.py's FLASK_ENV handling. create_app() is called for its side
effects -- configuring `celery` (broker/backend URL, the Flask-app-context
Task wrapper) and importing app.notifications.tasks so `notify` lands in
the task registry -- not for the Flask app object itself, which this
process has no use for.
"""
import os

from app import create_app
from app.extensions import celery  # noqa: F401 -- re-exported for `-A celery_worker.celery`

create_app(os.environ.get("FLASK_ENV", "development"))
