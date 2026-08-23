"""Phase 9: /health is what Render/Railway poll to decide an instance is
ready (and later, still alive) -- see app/__init__.py's health() for why it
checks real DB connectivity rather than just returning 200 unconditionally.
"""


def test_health_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json == {"status": "ok"}


def test_health_reports_db_failure(client, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr("app.extensions.db.session.execute", boom)

    res = client.get("/health")
    assert res.status_code == 503
    assert res.json["status"] == "error"


def test_health_is_not_under_api_prefix(client):
    # Deliberate: infra health checks shouldn't be subject to /api/*'s CORS
    # scoping or error-shape conventions -- see app/__init__.py's comment.
    res = client.get("/api/health")
    assert res.status_code == 404
