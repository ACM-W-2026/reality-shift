"""Fetch a single private Supabase Storage object into an ephemeral backend path."""

import hashlib
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_OBJECT_BYTES = 32 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_private_object(url, service_key, bucket, object_name):
    address = urlsplit(url)
    parts = object_name.split("/")
    if (
        address.scheme != "https"
        or not address.hostname
        or not address.hostname.endswith(".supabase.co")
        or address.username is not None
        or address.query
        or address.fragment
        or not service_key
        or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", bucket)
        or any(part in {"", ".", ".."} for part in parts)
    ):
        raise ValueError("Invalid private storage configuration")
    origin = f"{address.scheme}://{address.netloc}"
    path = f"/storage/v1/object/authenticated/{quote(bucket, safe='')}/{quote(object_name, safe='/')}"
    request = Request(
        origin + path,
        headers={
            "Accept": "application/octet-stream",
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
        },
    )
    return build_opener(NoRedirect()).open(request, timeout=30)


def _copy_verified(stream, destination, expected):
    digest = hashlib.sha256()
    length = 0
    with destination.open("xb") as output:
        while chunk := stream.read(1024 * 1024):
            length += len(chunk)
            if length > MAX_OBJECT_BYTES:
                raise ValueError("Private object exceeds release bounds")
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError("Private object checksum mismatch")
    os.chmod(destination, 0o600)


def verify_private_asset(root, version, expected):
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("Private pack release is unavailable")
    if root.resolve(strict=True) != root:
        raise ValueError("Private pack release path is invalid")
    asset = root / "assets" / "briefing.txt"
    marker = root / ".asset-sha256"
    release = root / ".pack-release"
    if any(path.is_symlink() for path in (asset, marker, release)):
        raise ValueError("Private pack release path is invalid")
    try:
        with asset.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if (
            marker.read_text().strip() != expected
            or release.read_text().strip() != version
            or digest != expected
        ):
            raise ValueError("Private pack release does not match its version")
    except OSError:
        raise ValueError("Private pack release is incomplete") from None
    return root


def install_private_asset(
    parent, version, expected, storage_url, service_key, bucket, object_name
):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", version):
        raise ValueError("Invalid private pack release")
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Expected a trusted SHA-256 checksum")
    if not parent.is_absolute():
        raise ValueError("Private release path must be absolute")
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if parent.resolve(strict=True) != parent:
        raise ValueError("Private release path must not traverse symlinks")
    os.chmod(parent, 0o700)
    target = parent / version
    if target.exists() or target.is_symlink():
        return verify_private_asset(target, version, expected)

    old_mask = os.umask(0o077)
    try:
        with TemporaryDirectory(prefix=".incoming-", dir=parent) as staging:
            staged = Path(staging)
            asset = staged / "assets" / "briefing.txt"
            asset.parent.mkdir(mode=0o700)
            with open_private_object(
                storage_url, service_key, bucket, object_name
            ) as source:
                _copy_verified(source, asset, expected)
            for name, value in (
                (".asset-sha256", expected),
                (".pack-release", version),
            ):
                marker = staged / name
                marker.write_text(value + "\n")
                os.chmod(marker, 0o600)
            os.rename(staged, target)
    finally:
        os.umask(old_mask)
    os.chmod(target, 0o700)
    return target
