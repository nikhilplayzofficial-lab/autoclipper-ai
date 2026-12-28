from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Tuple
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret, encrypt_secret
from app.models.schema import SocialAccount

logger = logging.getLogger(__name__)

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
META_SCOPES = [
    "instagram_basic",
    "instagram_content_publish",
    "pages_show_list",
    "pages_read_engagement",
]


def get_youtube_auth_url(state: str) -> str:
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(YOUTUBE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


def get_instagram_auth_url(state: str) -> str:
    params = {
        "client_id": settings.meta_app_id,
        "redirect_uri": settings.meta_redirect_uri,
        "scope": ",".join(META_SCOPES),
        "response_type": "code",
        "state": state,
    }
    return f"https://www.facebook.com/{settings.meta_graph_version}/dialog/oauth?{urlencode(params)}"


async def exchange_youtube_code(db: Session, user_id: str, code: str) -> SocialAccount:
    async with httpx.AsyncClient(timeout=20.0) as client:
        tok_res = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        tok_res.raise_for_status()
        tokens = tok_res.json()
        access_token = tokens["access_token"]
        refresh_token = tokens.get("refresh_token", "")
        expires_in = int(tokens.get("expires_in", 3600))

        ch_res = await client.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        ch_res.raise_for_status()
        items = ch_res.json().get("items", [])
        acct_id = items[0]["id"] if items else ""
        snip = items[0].get("snippet", {}) if items else {}

    acct = _upsert_social(
        db,
        user_id=user_id,
        platform="youtube",
        account_id=acct_id,
        account_name=snip.get("title", "YouTube Channel"),
        account_handle=snip.get("customUrl", ""),
        avatar_url=snip.get("thumbnails", {}).get("default", {}).get("url", ""),
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
        scopes=YOUTUBE_SCOPES,
    )
    return acct


async def exchange_instagram_code(db: Session, user_id: str, code: str) -> SocialAccount:
    base = f"https://graph.facebook.com/{settings.meta_graph_version}"
    async with httpx.AsyncClient(timeout=20.0) as client:
        short_res = await client.get(
            f"{base}/oauth/access_token",
            params={
                "client_id": settings.meta_app_id,
                "redirect_uri": settings.meta_redirect_uri,
                "client_secret": settings.meta_app_secret,
                "code": code,
            },
        )
        short_res.raise_for_status()
        short_token = short_res.json()["access_token"]

        long_res = await client.get(
            f"{base}/oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": settings.meta_app_id,
                "client_secret": settings.meta_app_secret,
                "fb_exchange_token": short_token,
            },
        )
        long_data = long_res.json() if long_res.status_code == 200 else {"access_token": short_token, "expires_in": 3600}
        access_token = long_data["access_token"]
        expires_in = int(long_data.get("expires_in", 60 * 24 * 3600))

        # Discover linked Instagram Business/Creator Account via Facebook Pages
        pages_res = await client.get(
            f"{base}/me/accounts",
            params={"fields": "id,name,instagram_business_account{id,username,profile_picture_url}", "access_token": access_token},
        )
        pages_res.raise_for_status()
        ig_id, ig_name, ig_handle, ig_avatar = "", "Instagram Account", "", ""
        for page in pages_res.json().get("data", []):
            ig = page.get("instagram_business_account")
            if ig:
                ig_id = ig["id"]
                ig_handle = f"@{ig.get('username', '')}" if ig.get("username") else ""
                ig_name = ig.get("username") or page.get("name") or "Instagram Account"
                ig_avatar = ig.get("profile_picture_url", "")
                break

    if not ig_id:
        raise RuntimeError(
            "No Instagram Business or Creator account linked to your Meta Pages. "
            "Convert your Instagram account to Business/Creator and connect it to a Facebook Page."
        )

    return _upsert_social(
        db,
        user_id=user_id,
        platform="instagram",
        account_id=ig_id,
        account_name=ig_name,
        account_handle=ig_handle,
        avatar_url=ig_avatar,
        access_token=access_token,
        refresh_token="",
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
        scopes=META_SCOPES,
    )


def _upsert_social(
    db: Session,
    user_id: str,
    platform: str,
    account_id: str,
    account_name: str,
    account_handle: str,
    avatar_url: str,
    access_token: str,
    refresh_token: str,
    expires_at: datetime,
    scopes: list[str],
) -> SocialAccount:
    acct = db.query(SocialAccount).filter(SocialAccount.user_id == user_id, SocialAccount.platform == platform).first()
    if not acct:
        acct = SocialAccount(user_id=user_id, platform=platform)
        db.add(acct)
    acct.status = "connected"
    acct.account_id = account_id
    acct.account_name = account_name
    acct.account_handle = account_handle
    acct.avatar_url = avatar_url
    acct.access_token_encrypted = encrypt_secret(access_token)
    if refresh_token:
        acct.refresh_token_encrypted = encrypt_secret(refresh_token)
    acct.token_expires_at = expires_at
    acct.scopes = scopes
    acct.last_error = ""
    acct.connected_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(acct)
    return acct


def _refresh_youtube_token_sync(db: Session, acct: SocialAccount) -> str:
    access_token = decrypt_secret(acct.access_token_encrypted)
    refresh_token = decrypt_secret(acct.refresh_token_encrypted)
    if acct.token_expires_at and acct.token_expires_at > datetime.now(timezone.utc) + timedelta(minutes=2):
        return access_token
    if not refresh_token or not settings.youtube_oauth_configured:
        return access_token
    r = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=20.0,
    )
    if r.status_code == 200:
        data = r.json()
        access_token = data["access_token"]
        acct.access_token_encrypted = encrypt_secret(access_token)
        acct.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(data.get("expires_in", 3600)))
        db.commit()
    return access_token


def publish_to_youtube_shorts(
    db: Session,
    acct: SocialAccount,
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
) -> Tuple[str, str]:
    """Upload a vertical video as a YouTube Short via official YouTube Data API v3 resumable upload."""
    access_token = _refresh_youtube_token_sync(db, acct)
    if not access_token:
        raise RuntimeError("YouTube OAuth token missing or expired. Reconnect your account in Settings.")

    file_size = video_path.stat().st_size
    metadata = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": [t.lstrip("#") for t in tags[:15]],
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    init_res = httpx.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/mp4",
        },
        json=metadata,
        timeout=30.0,
    )
    if init_res.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload init failed (HTTP {init_res.status_code}): {init_res.text[:300]}")
    upload_url = init_res.headers.get("Location")
    if not upload_url:
        raise RuntimeError("YouTube did not return a resumable upload Location header.")

    with video_path.open("rb") as f:
        put_res = httpx.put(
            upload_url,
            content=f.read(),
            headers={"Content-Type": "video/mp4", "Content-Length": str(file_size)},
            timeout=180.0,
        )
    if put_res.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload transfer failed (HTTP {put_res.status_code}): {put_res.text[:300]}")

    vid_id = put_res.json()["id"]
    return vid_id, f"https://youtube.com/shorts/{vid_id}"


def publish_to_instagram_reels(
    acct: SocialAccount,
    public_video_url: str,
    caption: str,
) -> Tuple[str, str]:
    """
    Publish an Instagram Reel via official Meta Graph API.
    Note: Meta requires public_video_url to be HTTPS-reachable by Meta's servers (e.g., S3/CDN/tunnel).
    """
    access_token = decrypt_secret(acct.access_token_encrypted)
    if not access_token or not acct.account_id:
        raise RuntimeError("Instagram OAuth token or business account ID missing. Reconnect in Settings.")
    if not public_video_url.startswith("https://"):
        raise RuntimeError(
            "Instagram Graph API requires a publicly reachable HTTPS video URL. "
            "Configure S3_BUCKET / S3_ENDPOINT_URL or set PUBLIC_BASE_URL to your HTTPS domain."
        )

    base = f"https://graph.facebook.com/{settings.meta_graph_version}"
    create_res = httpx.post(
        f"{base}/{acct.account_id}/media",
        data={
            "media_type": "REELS",
            "video_url": public_video_url,
            "caption": caption[:2200],
            "share_to_feed": "true",
            "access_token": access_token,
        },
        timeout=30.0,
    )
    if create_res.status_code != 200:
        raise RuntimeError(f"Instagram Reels container creation failed: {create_res.text[:300]}")
    container_id = create_res.json()["id"]

    # Poll container readiness
    import time

    for _ in range(18):
        st_res = httpx.get(
            f"{base}/{container_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=15.0,
        )
        if st_res.status_code == 200:
            code = st_res.json().get("status_code")
            if code == "FINISHED":
                break
            if code == "ERROR":
                raise RuntimeError(f"Instagram video processing error: {st_res.json()}")
        time.sleep(3)

    pub_res = httpx.post(
        f"{base}/{acct.account_id}/media_publish",
        data={"creation_id": container_id, "access_token": access_token},
        timeout=30.0,
    )
    if pub_res.status_code != 200:
        raise RuntimeError(f"Instagram Reels publish failed: {pub_res.text[:300]}")
    post_id = pub_res.json()["id"]

    perm_url = f"https://www.instagram.com/reels/{post_id}/"
    meta_res = httpx.get(f"{base}/{post_id}", params={"fields": "permalink", "access_token": access_token}, timeout=15.0)
    if meta_res.status_code == 200 and meta_res.json().get("permalink"):
        perm_url = meta_res.json()["permalink"]
    return post_id, perm_url
