from __future__ import annotations

import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.schema import SocialAccount, User
from app.schemas.api import SocialAccountStatus
from app.services.social_oauth import (
    exchange_instagram_code,
    exchange_youtube_code,
    get_instagram_auth_url,
    get_youtube_auth_url,
)

router = APIRouter(prefix="/api/social", tags=["social"])

# Short-lived in-memory OAuth state mapping (state -> user_id)
_oauth_states: dict[str, str] = {}


@router.get("/accounts", response_model=list[SocialAccountStatus])
def get_social_accounts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    existing = {
        a.platform: a
        for a in db.query(SocialAccount).filter(SocialAccount.user_id == user.id).all()
    }
    out: list[SocialAccountStatus] = []

    for platform, configured, hint in [
        (
            "youtube",
            settings.youtube_oauth_configured,
            "Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI in .env (enable YouTube Data API v3 in Google Cloud Console).",
        ),
        (
            "instagram",
            settings.instagram_oauth_configured,
            "Set META_APP_ID, META_APP_SECRET, META_REDIRECT_URI, and an HTTPS PUBLIC_BASE_URL (or S3_BUCKET) in .env for Reels publishing.",
        ),
    ]:
        acct = existing.get(platform)
        if acct and acct.status == "connected":
            out.append(
                SocialAccountStatus(
                    platform=platform,
                    configured=configured,
                    status=acct.status,
                    account_id=acct.account_id,
                    account_name=acct.account_name,
                    account_handle=acct.account_handle,
                    avatar_url=acct.avatar_url,
                    scopes=acct.scopes or [],
                    last_error=acct.last_error,
                    connected_at=acct.connected_at,
                    setup_hint="" if configured else hint,
                )
            )
        else:
            out.append(
                SocialAccountStatus(
                    platform=platform,
                    configured=configured,
                    status="disconnected" if configured else "not_configured",
                    last_error=acct.last_error if acct else "",
                    setup_hint=hint,
                )
            )
    return out


@router.get("/{platform}/auth-url")
def get_oauth_url(platform: str, user: User = Depends(get_current_user)):
    if platform == "youtube":
        if not settings.youtube_oauth_configured:
            raise HTTPException(
                status_code=400,
                detail="YouTube OAuth is not configured yet. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env.",
            )
        state = secrets.token_urlsafe(24)
        _oauth_states[state] = user.id
        return {"auth_url": get_youtube_auth_url(state)}
    if platform == "instagram":
        if not settings.instagram_oauth_configured:
            raise HTTPException(
                status_code=400,
                detail="Instagram OAuth is not configured yet. Add META_APP_ID and META_APP_SECRET to .env.",
            )
        state = secrets.token_urlsafe(24)
        _oauth_states[state] = user.id
        return {"auth_url": get_instagram_auth_url(state)}
    raise HTTPException(status_code=404, detail="Unsupported platform.")


@router.get("/youtube/callback")
async def youtube_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
    db: Session = Depends(get_db),
):
    fe = settings.frontend_url.rstrip("/")
    if error or not code:
        return RedirectResponse(f"{fe}/settings?{urlencode({'oauth': 'youtube', 'status': 'error', 'msg': error or 'missing_code'})}")
    user_id = _oauth_states.pop(state, None)
    if not user_id:
        return RedirectResponse(f"{fe}/settings?{urlencode({'oauth': 'youtube', 'status': 'error', 'msg': 'invalid_state'})}")
    try:
        await exchange_youtube_code(db, user_id, code)
        return RedirectResponse(f"{fe}/settings?oauth=youtube&status=connected")
    except Exception as exc:
        return RedirectResponse(f"{fe}/settings?{urlencode({'oauth': 'youtube', 'status': 'error', 'msg': str(exc)[:180]})}")


@router.get("/instagram/callback")
async def instagram_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
    db: Session = Depends(get_db),
):
    fe = settings.frontend_url.rstrip("/")
    if error or not code:
        return RedirectResponse(f"{fe}/settings?{urlencode({'oauth': 'instagram', 'status': 'error', 'msg': error or 'missing_code'})}")
    user_id = _oauth_states.pop(state, None)
    if not user_id:
        return RedirectResponse(f"{fe}/settings?{urlencode({'oauth': 'instagram', 'status': 'error', 'msg': 'invalid_state'})}")
    try:
        await exchange_instagram_code(db, user_id, code)
        return RedirectResponse(f"{fe}/settings?oauth=instagram&status=connected")
    except Exception as exc:
        return RedirectResponse(f"{fe}/settings?{urlencode({'oauth': 'instagram', 'status': 'error', 'msg': str(exc)[:180]})}")


@router.delete("/{platform}", status_code=204)
def disconnect_social(platform: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = db.query(SocialAccount).filter(SocialAccount.user_id == user.id, SocialAccount.platform == platform).first()
    if acct:
        db.delete(acct)
        db.commit()
