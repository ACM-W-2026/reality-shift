"""Install and validate a versioned synthetic rehearsal asset from private storage."""

import argparse

from app.core.settings import Settings
from app.engine.private_storage import install_private_asset, verify_private_asset
from app.services.content import load_pack


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    try:
        settings = Settings()
        required = (
            settings.supabase_url,
            settings.supabase_service_role_key,
            settings.pack_storage_bucket,
            settings.pack_storage_object,
            settings.synthetic_pack_release,
            settings.synthetic_asset_sha256,
            settings.synthetic_pack_fingerprint,
        )
        if (
            settings.app_env != "staging"
            or not settings.enable_synthetic
            or not all(required)
            or not settings.private_data_dir.is_absolute()
            or settings.private_data_dir.name != settings.synthetic_pack_release
        ):
            raise ValueError("Incomplete synthetic staging configuration")
        install_private_asset(
            settings.private_data_dir.parent,
            settings.synthetic_pack_release,
            settings.synthetic_asset_sha256,
            settings.supabase_url,
            settings.supabase_service_role_key,
            settings.pack_storage_bucket,
            settings.pack_storage_object,
        )
        verify_private_asset(
            settings.private_data_dir,
            settings.synthetic_pack_release,
            settings.synthetic_asset_sha256,
        )
        pack = load_pack(settings.private_data_dir, synthetic=True)
        if pack.fingerprint != settings.synthetic_pack_fingerprint:
            raise ValueError("Synthetic pack fingerprint mismatch")
    except Exception:  # noqa: BLE001 - never expose a storage URL or credential
        parser.exit(1, "Private synthetic staging pack could not be validated.\n")
    print(f"Validated synthetic pack release {settings.synthetic_pack_release}")


if __name__ == "__main__":
    main()
