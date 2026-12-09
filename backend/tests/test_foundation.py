import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.settings import Settings
from app.main import create_app


def test_health_without_database():
    with TestClient(create_app(Settings(_env_file=None, database_url=None))) as client:
        assert client.get("/health/live").json() == {"status": "ok"}
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "database_unavailable"


def test_exact_origin_cors():
    origin = "http://127.0.0.1:5173"
    with TestClient(
        create_app(Settings(_env_file=None, cors_origins=[origin]))
    ) as client:
        response = client.options(
            "/health/live",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        assert response.headers["access-control-allow-origin"] == origin
        response = client.get(
            "/health/live", headers={"Origin": f"{origin}.example.com"}
        )
        assert "access-control-allow-origin" not in response.headers


def test_development_sse():
    with TestClient(
        create_app(Settings(_env_file=None, app_env="development"))
    ) as client:
        response = client.get("/dev/stream")
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.text.count("event: smoke\n") == 2
        assert '"sequence": 2' in response.text


def test_production_disables_development_routes():
    settings = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql://user@localhost/database",
        cors_origins=["https://app.example.com"],
    )
    with TestClient(create_app(settings)) as client:
        for path in ("/dev/stream", "/docs", "/openapi.json"):
            response = client.get(path)
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "not_found"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["strict-transport-security"] == "max-age=31536000"


@pytest.mark.parametrize(
    "origin", ["*", "https://*.example.com", "https://foo.example/path"]
)
def test_invalid_origins(origin):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=[origin])
