import hashlib
import io
import stat

import pytest

from app.engine import private_storage


def test_private_asset_install_is_atomic_versioned_and_idempotent(
    tmp_path, monkeypatch
):
    payload = b"synthetic rehearsal asset\n"
    digest = hashlib.sha256(payload).hexdigest()

    def fetch(*_args):
        return io.BytesIO(payload)

    monkeypatch.setattr(private_storage, "open_private_object", fetch)
    parent = (tmp_path / "runtime").resolve()
    installed = private_storage.install_private_asset(
        parent,
        "synthetic-v1",
        digest,
        "https://project.supabase.co",
        "server-secret",
        "reality-shift-private",
        "synthetic/v1/assets/briefing.txt",
    )
    assert (installed / "assets/briefing.txt").read_bytes() == payload
    assert (installed / ".asset-sha256").read_text().strip() == digest
    assert (installed / ".pack-release").read_text().strip() == "synthetic-v1"
    assert stat.S_IMODE(installed.stat().st_mode) == 0o700
    assert stat.S_IMODE((installed / "assets/briefing.txt").stat().st_mode) == 0o600

    monkeypatch.setattr(
        private_storage,
        "open_private_object",
        lambda *_args: pytest.fail("matching release should be reused"),
    )
    assert (
        private_storage.install_private_asset(
            parent,
            "synthetic-v1",
            digest,
            "https://project.supabase.co",
            "server-secret",
            "reality-shift-private",
            "synthetic/v1/assets/briefing.txt",
        )
        == installed
    )


def test_private_asset_checksum_failure_leaves_no_partial_release(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        private_storage,
        "open_private_object",
        lambda *_args: io.BytesIO(b"wrong content"),
    )
    parent = (tmp_path / "runtime").resolve()
    with pytest.raises(ValueError, match="checksum mismatch"):
        private_storage.install_private_asset(
            parent,
            "synthetic-v1",
            "0" * 64,
            "https://project.supabase.co",
            "server-secret",
            "reality-shift-private",
            "synthetic/v1/assets/briefing.txt",
        )
    assert list(parent.iterdir()) == []


def test_private_storage_refuses_redirecting_or_untrusted_paths(monkeypatch):
    def fail(*_args, **_kwargs):
        pytest.fail("invalid storage request must not be sent")

    monkeypatch.setattr(private_storage, "build_opener", fail)
    for url, object_name in (
        ("http://project.supabase.co", "synthetic/v1/file"),
        ("https://other.example", "synthetic/v1/file"),
        ("https://project.supabase.co", "synthetic/../file"),
    ):
        with pytest.raises(ValueError, match="Invalid private storage"):
            private_storage.open_private_object(
                url, "server-secret", "private", object_name
            )
