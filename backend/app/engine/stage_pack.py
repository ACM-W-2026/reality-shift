"""Install an approved production pack on a backend-only disk."""

import argparse
import hashlib
import os
import re
import shutil
import tarfile
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.settings import Settings
from app.engine.catalog import SET_IDS
from app.engine.private_storage import _copy_verified, open_private_object
from app.services.content import Manifest, load_pack

MAX_BYTES = 1024**3


def unpack(archive, target):
    total = 0
    seen = set()
    with tarfile.open(archive, "r:gz") as source:
        for member in source:
            path = Path(member.name)
            if (
                path.is_absolute()
                or not path.parts
                or ".." in path.parts
                or path.parts[0] != "sets"
                or (len(path.parts) > 1 and path.parts[1] not in SET_IDS)
                or path in seen
                or not (member.isdir() or member.isreg())
            ):
                raise ValueError("Invalid archive entry")
            seen.add(path)
            total += member.size
            if total > MAX_BYTES or len(seen) > 5000:
                raise ValueError("Archive exceeds release bounds")
            destination = target / path
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with (
                    source.extractfile(member) as data,
                    destination.open("xb") as output,
                ):
                    shutil.copyfileobj(data, output)


def unpack_split(archive, target, storage):
    origin, key, bucket, object_name = storage
    prefix = object_name.removesuffix("/backend.zip")
    total = 0
    seen = set()
    with zipfile.ZipFile(archive) as source:
        for member in source.infolist():
            path = Path(member.filename)
            if (
                path.is_absolute()
                or ".." in path.parts
                or path in seen
                or member.is_dir()
                or not (
                    path.parts == ("event_policy.json",)
                    or (
                        len(path.parts) >= 3
                        and path.parts[0] == "sets"
                        and path.parts[1] in SET_IDS
                        and path.parts[2] != "assets"
                    )
                )
            ):
                raise ValueError("Invalid bootstrap entry")
            seen.add(path)
            total += member.file_size
            if total > 8 * 1024**2 or len(seen) > 500:
                raise ValueError("Bootstrap exceeds release bounds")
            destination = target / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            with source.open(member) as data, destination.open("xb") as output:
                shutil.copyfileobj(data, output)
    for set_id in SET_IDS:
        root = target / "sets" / set_id
        manifest = Manifest.model_validate_json((root / "manifest.json").read_bytes())
        assets = {}
        for spec in manifest.assets.values():
            if not re.fullmatch(
                r"assets/asset-[a-f0-9]{16}\.(jpg|webp|png)", spec.path
            ):
                raise ValueError("Invalid runtime object name")
            if spec.path in assets and assets[spec.path] != spec.sha256:
                raise ValueError("Conflicting runtime object checksum")
            assets[spec.path] = spec.sha256
        for path, checksum in assets.items():
            destination = root / path
            destination.parent.mkdir(exist_ok=True)
            with open_private_object(
                origin, key, bucket, f"{prefix}/sets/{set_id}/{destination.name}"
            ) as stream:
                _copy_verified(stream, destination, checksum)


def install(
    parent,
    version,
    expected,
    archive_path,
    url,
    *,
    storage=None,
    expected_fingerprint=None,
):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", version):
        raise ValueError("Invalid release version")
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Expected a trusted SHA-256 checksum")
    if not parent.is_absolute():
        raise ValueError("Use an absolute backend-only pack path")
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if parent.resolve(strict=True) != parent:
        raise ValueError("Pack path must not traverse symlinks")
    if url is not None:
        raise ValueError("Use the private object storage source, not a download URL")
    sources = sum((archive_path is not None, storage is not None))
    if sources != 1:
        raise ValueError("Select exactly one private pack source")
    target = parent / version
    if target.exists() or target.is_symlink():
        if (
            target.is_symlink()
            or (target / ".archive-sha256").is_symlink()
            or (target / ".archive-sha256").read_text().strip() != expected
        ):
            raise ValueError("Release already exists with a different checksum")
        fingerprint = load_pack(target, synthetic=False).fingerprint
        if expected_fingerprint and fingerprint != expected_fingerprint:
            raise ValueError("Installed pack fingerprint mismatch")
        return fingerprint

    with TemporaryDirectory(prefix=".incoming-", dir=parent) as staging:
        work = Path(staging)
        staged_archive = work / "pack.tar.gz"
        digest = hashlib.sha256()
        length = 0
        if storage is not None:
            stream = open_private_object(*storage)
        else:
            stream = archive_path.open("rb")
        with stream, staged_archive.open("xb") as output:
            while chunk := stream.read(1024 * 1024):
                length += len(chunk)
                if length > MAX_BYTES:
                    raise ValueError("Archive exceeds release bounds")
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != expected:
            raise ValueError("Archive checksum mismatch")
        extracted = work / "release"
        extracted.mkdir()
        if storage is not None and storage[3] == f"{version}/backend.zip":
            unpack_split(staged_archive, extracted, storage)
        else:
            unpack(staged_archive, extracted)
        receipt = extracted / ".archive-sha256"
        with receipt.open("x") as output:
            output.write(expected + "\n")
        pack = load_pack(extracted, synthetic=False)
        if pack.synthetic:
            raise ValueError("Synthetic pack cannot be released")
        if expected_fingerprint and pack.fingerprint != expected_fingerprint:
            raise ValueError("Private pack fingerprint mismatch")
        extracted.rename(target)
        return pack.fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Optional backend-local archive")
    args = parser.parse_args()
    try:
        settings = Settings()
        release = settings.private_data_dir
        storage_config = (
            settings.supabase_url,
            settings.supabase_service_role_key,
            settings.pack_storage_bucket,
            settings.pack_storage_object,
        )
        storage = storage_config if all(storage_config) else None
        if (
            settings.app_env != "production"
            or (args.archive is not None) == (storage is not None)
            or not settings.pack_archive_sha256
            or not settings.pack_fingerprint
            or settings.private_data_dir.name != os.environ.get("PACK_RELEASE")
            or (
                storage is not None
                and settings.pack_storage_object
                not in {
                    f"production/{release.name}/pack.tar.gz",
                    f"{release.name}/backend.zip",
                }
            )
        ):
            raise ValueError("Select one versioned, validated production pack source")
        os.umask(0o077)
        fingerprint = install(
            release.parent,
            release.name,
            settings.pack_archive_sha256,
            args.archive,
            None,
            storage=storage,
            expected_fingerprint=settings.pack_fingerprint,
        )
    except Exception:  # noqa: BLE001 - never report private input or signed URLs
        parser.exit(
            1, "Pack staging failed. Check digest, release, archive and mount.\n"
        )
    print(f"Validated pack fingerprint {fingerprint}")


if __name__ == "__main__":
    main()
