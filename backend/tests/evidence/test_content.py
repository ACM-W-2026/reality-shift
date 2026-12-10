import json
from hashlib import sha256
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.settings import Settings
from app.engine.synthetic import SyntheticEvaluator
from app.services import content


def test_production_rejects_synthetic_configuration():
    with pytest.raises(ValidationError, match="Synthetic content is disabled"):
        Settings(
            _env_file=None,
            app_env="production",
            enable_synthetic=True,
            database_url="postgresql://user@localhost/database",
            cors_origins=["https://app.example.com"],
        )


def test_production_rejects_partial_rehearsal_configuration():
    with pytest.raises(ValidationError, match="Partial rehearsal"):
        Settings(
            _env_file=None,
            app_env="production",
            enable_partial_rehearsal=True,
            database_url="postgresql://user@localhost/database",
            cors_origins=["https://app.example.com"],
        )


def test_private_pack_validation_and_asset_path(tmp_path, monkeypatch):
    synthetic = content.load_pack(tmp_path, synthetic=True)
    monkeypatch.setattr(
        content.importlib,
        "import_module",
        lambda module: SimpleNamespace(evaluator=SyntheticEvaluator()),
    )
    for set_id, fixture in synthetic.sets.items():
        root = tmp_path / "sets" / set_id
        target = root / "assets" / "briefing.txt"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"test-only private delivery")
        manifest = fixture.manifest.model_dump(mode="json")
        manifest["assets"]["synthetic-briefing"]["sha256"] = sha256(
            target.read_bytes()
        ).hexdigest()
        for file, body in (
            ("manifest.json", manifest),
            ("public.json", {"puzzles": fixture.public}),
            ("private.json", {"puzzles": fixture.private}),
        ):
            (root / file).write_text(json.dumps(body))

    first = content.load_pack(tmp_path, synthetic=False)
    assert set(first.sets) == {"A", "B", "C"}
    assert (
        len(
            {
                tuple(fixture.public["wordle"]["operands"])
                for fixture in first.sets.values()
            }
        )
        == 3
    )
    assert not first.synthetic and first.fingerprint != synthetic.fingerprint
    assert first.fingerprint == content.load_pack(tmp_path, synthetic=False).fingerprint
    marker = tmp_path / "DEVELOPMENT_ONLY"
    marker.touch()
    with pytest.raises(ValueError, match="marker"):
        content.load_pack(tmp_path, synthetic=False)
    assert content.load_pack(
        tmp_path, synthetic=False, partial_rehearsal=True
    ).synthetic
    marker.unlink()
    with pytest.raises(ValueError, match="marker"):
        content.load_pack(tmp_path, synthetic=False, partial_rehearsal=True)
    asset = tmp_path / "sets" / "B" / "assets" / "briefing.txt"
    asset.write_bytes(b"modified image")
    with pytest.raises(ValueError, match="Asset checksum"):
        content.load_pack(tmp_path, synthetic=False)
    asset.unlink()
    outside = tmp_path / "unapproved.txt"
    outside.write_bytes(b"test-only private delivery")
    asset.symlink_to(outside)
    with pytest.raises(ValueError, match="Invalid private file path"):
        content.load_pack(tmp_path, synthetic=False)

    asset.unlink()
    asset.write_bytes(b"test-only private delivery")
    c_root = tmp_path / "sets" / "C"
    c_root.rename(tmp_path / "missing-set")
    with pytest.raises(FileNotFoundError):
        content.load_pack(tmp_path, synthetic=False)
    (tmp_path / "missing-set").rename(c_root)
    c_bank = c_root / "private.json"
    data = json.loads(c_bank.read_text())
    del data["puzzles"]["evidence-seal"]
    c_bank.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="all nine"):
        content.load_pack(tmp_path, synthetic=False)
