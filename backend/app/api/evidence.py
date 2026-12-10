import secrets
from datetime import timedelta

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from sqlalchemy import delete

from app.api.game import Bearer
from app.engine.errors import missing
from app.models import AssetCapability, AssetUnlock
from app.schemas.game import AssetGrant
from app.services.limits import client_ip, limit
from app.services.sessions import (
    TOKEN,
    current_event,
    identity,
    now_utc,
    open_db,
    token_hash,
)

router = APIRouter(prefix="/api/v1/evidence/assets", tags=["evidence"])
ASSET_PATH = "/api/v1/evidence/assets"


def authorized_asset(db, request, bearer, asset_id):
    event = current_event(db, request, lock=True)
    active = identity(db, event, bearer, role="team", lock=True)
    content = request.app.state.pack.sets[active.actor.set_id]
    asset = content.manifest.assets.get(asset_id)
    if asset is None or db.get(AssetUnlock, (active.actor.id, asset_id)) is None:
        raise missing()
    return active, content, asset


@router.get("/{asset_id}/grant", response_model=AssetGrant)
def grant(asset_id: str, request: Request, bearer: Bearer):
    limit(request, "asset_ip", client_ip(request), 600, 600)
    with open_db(request) as db, db.begin():
        active, _, _ = authorized_asset(db, request, bearer, asset_id)
        limit(request, "asset_team", active.actor.id, 32, 60)
        now = now_utc()
        raw = secrets.token_urlsafe(32)
        expires_at = min(now + timedelta(seconds=90), active.expires_at)
        db.execute(
            delete(AssetCapability).where(
                AssetCapability.session_id == active.id,
                AssetCapability.expires_at <= now,
            )
        )
        db.add(
            AssetCapability(
                token_hash=token_hash(raw),
                session_id=active.id,
                asset_id=asset_id,
                expires_at=expires_at,
            )
        )
    return AssetGrant(
        url=f"{ASSET_PATH}/{asset_id}/content/{raw}", expires_at=expires_at
    )


@router.get("/{asset_id}/content/{capability}", response_class=FileResponse)
def deliver(asset_id: str, capability: str, request: Request, bearer: Bearer):
    limit(request, "asset_ip", client_ip(request), 600, 600)
    with open_db(request) as db, db.begin():
        active, content, asset = authorized_asset(db, request, bearer, asset_id)
        grant = (
            db.get(AssetCapability, token_hash(capability))
            if TOKEN.fullmatch(capability)
            else None
        )
        if (
            grant is None
            or grant.session_id != active.id
            or grant.asset_id != asset_id
            or grant.expires_at <= now_utc()
        ):
            raise missing()
        try:
            file = content.asset_path(asset)
        except (OSError, ValueError):
            raise missing() from None
    return FileResponse(file, media_type=asset.media_type)
