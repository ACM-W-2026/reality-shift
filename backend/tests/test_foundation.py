import hashlib
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.settings import Settings
from app.main import create_app
from app.services.content import load_pack


def staging_pack(root):
    asset = root / "assets" / "briefing.txt"
    asset.parent.mkdir(parents=True)
    shutil.copyfile(Path("fixtures/synthetic/assets/briefing.txt"), asset)
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()
    (root / ".asset-sha256").write_text(digest + "\n")
    (root / ".pack-release").write_text("synthetic-v1\n")
    fingerprint = load_pack(root, synthetic=True).fingerprint
    return {
        "private_data_dir": root,
        "supabase_url": "https://project.supabase.co",
        "supabase_service_role_key": "test-only-storage-key",
        "pack_storage_bucket": "reality-shift-private",
        "pack_storage_object": "synthetic/synthetic-v1/assets/briefing.txt",
        "synthetic_pack_release": "synthetic-v1",
        "synthetic_asset_sha256": digest,
        "synthetic_pack_fingerprint": fingerprint,
    }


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


def test_hosted_staging_disables_development_routes(tmp_path):
    settings = Settings(
        _env_file=None,
        app_env="staging",
        database_url="postgresql://user@staging-db.example.com/database?sslmode=require",
        event_slug="test-staging",
        enable_synthetic=True,
        cors_origins=["https://app.example.com"],
        **staging_pack(tmp_path / "synthetic-v1"),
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


@pytest.mark.parametrize(
    "database_url",
    [
        "postgresql://user@localhost/database?sslmode=require",
        "postgresql://user@database.example.com/database",
        "postgresql://user@database.example.com/database?sslmode=prefer",
        "postgresql://user@database.example.com/database?sslmode=require&hostaddr=127.0.0.1",
    ],
)
def test_hosted_requires_remote_postgres_with_tls(database_url):
    with pytest.raises(ValidationError, match="remote PostgreSQL with TLS"):
        Settings(
            _env_file=None,
            app_env="staging",
            database_url=database_url,
            event_slug="staging",
            enable_synthetic=True,
            cors_origins=["https://staging.example.com"],
        )


def test_lan_runtime_is_protected_and_accepts_only_private_ipv4_origins():
    settings = Settings(
        _env_file=None,
        app_env="lan",
        database_url="postgresql://reality:local-only@127.0.0.1:55432/reality",
        event_slug="lan-event",
        private_data_dir=Path("/srv/reality/private-pack"),
        cors_origins=["http://192.168.1.20:4173"],
    )
    assert settings.protected_runtime
    assert not settings.hosted
    app = create_app(settings)
    api = app
    while not hasattr(api, "routes"):
        api = api.app
    assert api.docs_url is None
    assert api.redoc_url is None
    assert api.openapi_url is None

    for origin in (
        "http://127.0.0.1:4173",
        "http://192.0.2.10:4173",
        "https://192.168.1.20:4173",
        "http://example.com:4173",
    ):
        with pytest.raises(ValidationError, match="private IPv4"):
            Settings(
                _env_file=None,
                app_env="lan",
                database_url="postgresql://reality@127.0.0.1/reality",
                event_slug="lan-event",
                private_data_dir=Path("/srv/reality/private-pack"),
                cors_origins=[origin],
            )


def test_lan_runtime_rejects_synthetic_packs_and_requires_tls_for_remote_db():
    with pytest.raises(ValidationError, match="approved local pack"):
        Settings(
            _env_file=None,
            app_env="lan",
            database_url="postgresql://reality@127.0.0.1/reality",
            event_slug="lan-event",
            private_data_dir=Path("/srv/reality/private-pack"),
            enable_synthetic=True,
            cors_origins=["http://192.168.1.20:4173"],
        )
    with pytest.raises(ValidationError, match="requires TLS"):
        Settings(
            _env_file=None,
            app_env="lan",
            database_url="postgresql://reality@db.example.net/reality",
            event_slug="lan-event",
            private_data_dir=Path("/srv/reality/private-pack"),
            cors_origins=["http://192.168.1.20:4173"],
        )


def test_hosted_readiness_requires_a_provisioned_event(game_event, tmp_path):
    settings, _ = game_event
    # This isolated test DB uses loopback; remote URL validation is tested separately.
    staging = settings.model_copy(
        update={"app_env": "staging", **staging_pack(tmp_path / "synthetic-v1")}
    )
    with TestClient(create_app(staging)) as client:
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.headers["X-Reality-Shift-Environment"] == "staging"

    missing = staging.model_copy(update={"event_slug": f"{staging.event_slug}-missing"})
    with TestClient(create_app(missing)) as client:
        assert client.get("/health/ready").status_code == 503
