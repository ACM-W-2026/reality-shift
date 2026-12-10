"""Verify and upload a release to the existing private Supabase bucket."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, build_opener

from app.engine.private_storage import NoRedirect, open_private_object


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--verify-local", action="store_true")
    args = parser.parse_args()
    root = args.release.resolve()
    plan = json.loads((root / "storage_plan.json").read_text())
    manifest = json.loads((root / "runtime_object_manifest.json").read_text())
    bootstrap = plan["backend_only_object"]
    rows = [*manifest["objects"], bootstrap]
    keys = {row["object_key"] for row in rows}
    total = sum(row["stored_bytes"] for row in rows)
    if (
        plan["release"] != root.name
        or len(keys) != len(rows)
        or len(rows) != plan["content_object_count"]
        or total != plan["total_object_bytes"]
    ):
        raise ValueError("Inventory mismatch")

    def checked_bytes(row):
        key = row["object_key"]
        relative = (
            Path(key).parent.relative_to(root.name) / row["path"]
            if "asset_id" in row
            else Path(row["path"])
        )
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not key.startswith(root.name + "/"):
            raise ValueError("Object outside release")
        data = path.read_bytes()
        if (
            len(data) != row["stored_bytes"]
            or len(data) > 32 * 1024**2
            or hashlib.sha256(data).hexdigest() != row["sha256"]
        ):
            raise ValueError("Integrity mismatch")
        return data

    for row in rows:
        checked_bytes(row)
    if not args.verify_local:
        url = os.environ["SUPABASE_URL"].rstrip("/")
        token = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        bucket = "reality-shift-private"
        opener = build_opener(NoRedirect())
        # Check the project and bucket before transmitting any release bytes.
        with open_private_object(
            url, token, bucket, "synthetic/synthetic-v1/assets/briefing.txt"
        ):
            pass
        headers = {"apikey": token, "Authorization": f"Bearer {token}"}
        with opener.open(
            Request(f"{url}/storage/v1/bucket/{bucket}", headers=headers), timeout=30
        ) as response:
            if json.load(response).get("public") is not False:
                raise ValueError("Target bucket must be private")
        for row in rows:
            key = row["object_key"]
            data = checked_bytes(row)
            try:
                with open_private_object(url, token, bucket, key) as response:
                    stored = response.read(len(data) + 1)
            except HTTPError as error:
                if error.code not in {400, 404}:
                    raise
                request = Request(
                    f"{url}/storage/v1/object/{bucket}/{quote(key, safe='/')}",
                    data=data,
                    headers={
                        "apikey": token,
                        "Authorization": f"Bearer {token}",
                        "Content-Type": row.get("media_type", "application/zip"),
                        "x-upsert": "false",
                    },
                    method="POST",
                )
                with opener.open(request, timeout=60):
                    pass
                with open_private_object(url, token, bucket, key) as response:
                    stored = response.read(len(data) + 1)
            if stored != data:
                raise ValueError("Stored object differs from release")
    print(f"Verified {len(rows)} objects, {total:,} bytes")


if __name__ == "__main__":
    main()
