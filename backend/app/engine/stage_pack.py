"""Install an approved production pack on a backend-only disk."""

import argparse
import hashlib
import os
import re
import shutil
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from app.core.settings import Settings
from app.engine.catalog import SET_IDS
from app.services.content import load_pack

MAX_BYTES = 1024**3


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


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


def install(parent, version, expected, archive_path, url):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", version):
        raise ValueError("Invalid release version")
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Expected a trusted SHA-256 checksum")
    if not parent.is_absolute() or parent.resolve(strict=True) != parent:
        raise ValueError("Use the absolute backend disk mount")
    target = parent / version
    if target.exists() or target.is_symlink():
        if (
            target.is_symlink()
            or (target / ".archive-sha256").read_text().strip() != expected
        ):
            raise ValueError("Release already exists with a different checksum")
        return load_pack(target, synthetic=False).fingerprint

    with TemporaryDirectory(prefix=".incoming-", dir=parent) as staging:
        work = Path(staging)
        staged_archive = work / "pack.tar.gz"
        digest = hashlib.sha256()
        length = 0
        if url:
            address = urlsplit(url)
            if address.scheme != "https" or not address.hostname or address.username:
                raise ValueError("Pack source must be a private HTTPS download")
            stream = build_opener(NoRedirect()).open(url, timeout=30)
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
        unpack(staged_archive, extracted)
        receipt = extracted / ".archive-sha256"
        with receipt.open("x") as output:
            output.write(expected + "\n")
        pack = load_pack(extracted, synthetic=False)
        if pack.synthetic:
            raise ValueError("Synthetic pack cannot be released")
        extracted.rename(target)
        return pack.fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Optional backend-local archive")
    args = parser.parse_args()
    try:
        settings = Settings()
        release = settings.private_data_dir
        secret_url = os.environ.get("PACK_DOWNLOAD_URL")
        if settings.app_env != "production" or bool(args.archive) == bool(secret_url):
            raise ValueError("Select exactly one production release source")
        os.umask(0o077)
        fingerprint = install(
            release.parent,
            release.name,
            os.environ["PACK_ARCHIVE_SHA256"],
            args.archive,
            secret_url,
        )
    except Exception:  # noqa: BLE001 - never report private input or signed URLs
        parser.exit(
            1, "Pack staging failed. Check digest, release, archive and mount.\n"
        )
    print(f"Validated pack fingerprint {fingerprint}")


if __name__ == "__main__":
    main()
