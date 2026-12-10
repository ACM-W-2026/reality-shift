"""Install and validate a versioned synthetic rehearsal asset from private storage."""

import argparse
from urllib.error import HTTPError, URLError

from pydantic import ValidationError

from app.core.settings import Settings
from app.engine.private_storage import install_private_asset, verify_private_asset
from app.services.content import load_pack


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    try:
        settings = Settings()
    except ValidationError as exc:
        failures = sorted(
            {
                f"{'.'.join(str(part) for part in error['loc']) or 'settings'}: {error['msg']}"
                for error in exc.errors(include_input=False)
            }
        )
        parser.exit(1, f"Backend settings were rejected: {'; '.join(failures)}.\n")
    except Exception as exc:  # noqa: BLE001 - do not expose configuration values
        parser.exit(
            1,
            f"Backend settings could not be loaded ({type(exc).__name__}).\n",
        )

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
        parser.exit(1, "Synthetic staging configuration is incomplete or invalid.\n")

    try:
        install_private_asset(
            settings.private_data_dir.parent,
            settings.synthetic_pack_release,
            settings.synthetic_asset_sha256,
            settings.supabase_url,
            settings.supabase_service_role_key,
            settings.pack_storage_bucket,
            settings.pack_storage_object,
        )
    except HTTPError as exc:
        parser.exit(
            1,
            f"Private storage rejected the synthetic asset request (HTTP {exc.code}).\n",
        )
    except URLError:
        parser.exit(
            1, "Private storage could not be reached for the synthetic asset.\n"
        )
    except Exception:  # noqa: BLE001 - never expose credentials or object URLs
        parser.exit(1, "Synthetic asset download or checksum validation failed.\n")

    try:
        verify_private_asset(
            settings.private_data_dir,
            settings.synthetic_pack_release,
            settings.synthetic_asset_sha256,
        )
    except Exception:  # noqa: BLE001 - report only a safe failure category
        parser.exit(1, "Installed synthetic asset receipt validation failed.\n")

    try:
        pack = load_pack(settings.private_data_dir, synthetic=True)
    except Exception:  # noqa: BLE001 - report only a safe failure category
        parser.exit(1, "Synthetic pack content validation failed.\n")
    if pack.fingerprint != settings.synthetic_pack_fingerprint:
        parser.exit(
            1, "Synthetic pack fingerprint does not match the approved release.\n"
        )

    print(f"Validated synthetic pack release {settings.synthetic_pack_release}")


if __name__ == "__main__":
    main()
