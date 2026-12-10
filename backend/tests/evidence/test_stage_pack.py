import hashlib
import io
import tarfile

import pytest

from app.engine.stage_pack import install


def make_archive(path, name):
    with tarfile.open(path, "w:gz") as archive:
        entry = tarfile.TarInfo(name)
        entry.size = 1
        archive.addfile(entry, io.BytesIO(b"x"))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_wrong_digest_does_not_install(tmp_path):
    archive = tmp_path / "pack.tar.gz"
    make_archive(archive, "sets/A/manifest.json")
    with pytest.raises(ValueError, match="checksum mismatch"):
        install(tmp_path.resolve(), "release", "0" * 64, archive, None)
    assert list(tmp_path.iterdir()) == [archive]


def test_archive_cannot_escape_mount(tmp_path):
    archive = tmp_path / "pack.tar.gz"
    checksum = make_archive(archive, "sets/A/../../escape")
    with pytest.raises(ValueError, match="Invalid archive entry"):
        install(tmp_path.resolve(), "release", checksum, archive, None)
    assert list(tmp_path.iterdir()) == [archive]


def test_incomplete_pack_never_publishes(tmp_path):
    archive = tmp_path / "pack.tar.gz"
    checksum = make_archive(archive, "sets/A/manifest.json")
    with pytest.raises((OSError, ValueError, ImportError)):
        install(tmp_path.resolve(), "release", checksum, archive, None)
    assert list(tmp_path.iterdir()) == [archive]
