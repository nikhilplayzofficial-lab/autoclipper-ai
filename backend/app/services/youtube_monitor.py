from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
CHANNEL_URL_ID_RE = re.compile(r"youtube\.com/channel/(UC[A-Za-z0-9_-]{22})")
HANDLE_RE = re.compile(r"youtube\.com/@([A-Za-z0-9._-]+)")
META_CHANNEL_ID_RE = re.compile(r'(?:channelId|externalId)"\s*content="(UC[A-Za-z0-9_-]{22})"|"(?:channelId|externalId)"\s*:\s*"(UC[A-Za-z0-9_-]{22})"')


def _normalize_url(raw: str) -> str:
    s = raw.strip()
    if not s.startswith(("http://", "https://")):
        if s.startswith("@"):
            return f"https://www.youtube.com/{s}"
        if CHANNEL_ID_RE.match(s):
            return f"https://www.youtube.com/channel/{s}"
        return f"https://www.youtube.com/@{s}"
    return s


async def resolve_youtube_channel(raw_url: str) -> Dict[str, Any]:
    """
    Resolve a YouTube channel URL / handle / channel ID using authorized public metadata
    (YouTube Data API v3 when YOUTUBE_API_KEY is configured, otherwise public channel metadata).
    """
    url = _normalize_url(raw_url)
    channel_id = ""
    handle = ""
    name = ""
    description = ""
    thumbnail_url = ""

    if CHANNEL_ID_RE.match(raw_url.strip()):
        channel_id = raw_url.strip()
    elif m := CHANNEL_URL_ID_RE.search(url):
        channel_id = m.group(1)
    if m := HANDLE_RE.search(url):
        handle = f"@{m.group(1)}"

    # 1. Preferred: Official YouTube Data API v3
    if settings.youtube_api_key:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                params: Dict[str, str] = {"part": "snippet,contentDetails", "key": settings.youtube_api_key}
                if channel_id:
                    params["id"] = channel_id
                elif handle:
                    params["forHandle"] = handle.lstrip("@")
                else:
                    params["forUsername"] = url.rstrip("/").split("/")[-1]
                r = await client.get("https://www.googleapis.com/youtube/v3/channels", params=params)
                if r.status_code == 200:
                    items = r.json().get("items", [])
                    if items:
                        item = items[0]
                        snip = item.get("snippet", {})
                        return {
                            "youtube_channel_id": item["id"],
                            "name": snip.get("title", handle or item["id"]),
                            "handle": snip.get("customUrl", handle),
                            "channel_url": f"https://www.youtube.com/channel/{item['id']}",
                            "description": snip.get("description", ""),
                            "thumbnail_url": snip.get("thumbnails", {}).get("high", {}).get("url", ""),
                            "resolved_via": "youtube_data_api",
                        }
        except Exception as exc:
            logger.warning("YouTube Data API resolve failed, falling back to public metadata: %s", exc)

    # 2. Fallback: public page metadata + RSS feed
    if not channel_id:
        try:
            async with httpx.AsyncClient(
                timeout=15.0,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (compatible; AutoClipperBot/1.0)"},
            ) as client:
                r = await client.get(url)
                if r.status_code == 200:
                    text = r.text
                    match = META_CHANNEL_ID_RE.search(text)
                    if match:
                        channel_id = match.group(1) or match.group(2) or ""
                    title_m = re.search(r'<meta\s+property="og:title"\s+content="([^"]+)"', text)
                    if title_m:
                        name = title_m.group(1)
                    desc_m = re.search(r'<meta\s+property="og:description"\s+content="([^"]*)"', text)
                    if desc_m:
                        description = desc_m.group(1)
                    img_m = re.search(r'<meta\s+property="og:image"\s+content="([^"]+)"', text)
                    if img_m:
                        thumbnail_url = img_m.group(1)
        except Exception as exc:
            logger.warning("Could not fetch channel page %s: %s", url, exc)

    if channel_id and not name:
        feed = await fetch_channel_rss_videos(channel_id)
        if feed.get("channel_name"):
            name = feed["channel_name"]

    if not channel_id:
        # Honest unresolved fallback ID so the user sees the real resolution error instead of fake data
        slug = re.sub(r"[^a-zA-Z0-9_-]", "", handle or url.rstrip("/").split("/")[-1])[:24] or "channel"
        channel_id = f"unresolved:{slug}"

    return {
        "youtube_channel_id": channel_id,
        "name": name or handle or channel_id,
        "handle": handle,
        "channel_url": f"https://www.youtube.com/channel/{channel_id}" if CHANNEL_ID_RE.match(channel_id) else url,
        "description": description,
        "thumbnail_url": thumbnail_url,
        "resolved_via": "public_metadata" if CHANNEL_ID_RE.match(channel_id) else "unresolved",
    }


async def fetch_channel_rss_videos(youtube_channel_id: str) -> Dict[str, Any]:
    """
    Fetch latest uploads from YouTube's official Atom RSS feed (no API key required, no DRM bypass).
    """
    if not CHANNEL_ID_RE.match(youtube_channel_id):
        return {"channel_name": "", "videos": [], "error": "Channel ID not resolved yet. Provide a UC... channel ID or configure YOUTUBE_API_KEY."}

    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={youtube_channel_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            r = await client.get(rss_url)
            if r.status_code != 200:
                return {"channel_name": "", "videos": [], "error": f"RSS feed returned HTTP {r.status_code}"}
            root = ET.fromstring(r.text)
    except Exception as exc:
        return {"channel_name": "", "videos": [], "error": str(exc)}

    title_el = root.find("atom:title", ATOM_NS)
    channel_name = title_el.text.strip() if title_el is not None and title_el.text else ""
    videos: List[Dict[str, Any]] = []

    for entry in root.findall("atom:entry", ATOM_NS):
        vid_el = entry.find("yt:videoId", ATOM_NS)
        if vid_el is None or not vid_el.text:
            continue
        vid = vid_el.text.strip()
        t_el = entry.find("atom:title", ATOM_NS)
        pub_el = entry.find("atom:published", ATOM_NS)
        desc_el = entry.find("media:group/media:description", ATOM_NS)
        thumb_el = entry.find("media:group/media:thumbnail", ATOM_NS)

        pub_dt: Optional[datetime] = None
        if pub_el is not None and pub_el.text:
            try:
                pub_dt = datetime.fromisoformat(pub_el.text.replace("Z", "+00:00"))
            except ValueError:
                pub_dt = datetime.now(timezone.utc)

        videos.append(
            {
                "external_id": f"yt:{vid}",
                "video_id": vid,
                "title": (t_el.text or "Untitled").strip() if t_el is not None else "Untitled",
                "description": (desc_el.text or "").strip() if desc_el is not None else "",
                "source_url": f"https://www.youtube.com/watch?v={vid}",
                "thumbnail_url": thumb_el.attrib.get("url", f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg")
                if thumb_el is not None
                else f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                "published_at": pub_dt,
                "source_type": "youtube_rss",
            }
        )

    return {"channel_name": channel_name, "videos": videos, "error": ""}


async def fetch_latest_channel_videos(youtube_channel_id: str, max_results: int = 10) -> Dict[str, Any]:
    """Use YouTube Data API v3 when YOUTUBE_API_KEY is available, otherwise official RSS feed."""
    if settings.youtube_api_key and CHANNEL_ID_RE.match(youtube_channel_id):
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(
                    "https://www.googleapis.com/youtube/v3/search",
                    params={
                        "part": "snippet",
                        "channelId": youtube_channel_id,
                        "order": "date",
                        "type": "video",
                        "maxResults": max_results,
                        "key": settings.youtube_api_key,
                    },
                )
                if r.status_code == 200:
                    data = r.json()
                    videos = []
                    for item in data.get("items", []):
                        vid = item.get("id", {}).get("videoId")
                        if not vid:
                            continue
                        snip = item.get("snippet", {})
                        pub_dt = None
                        if snip.get("publishedAt"):
                            try:
                                pub_dt = datetime.fromisoformat(snip["publishedAt"].replace("Z", "+00:00"))
                            except ValueError:
                                pass
                        videos.append(
                            {
                                "external_id": f"yt:{vid}",
                                "video_id": vid,
                                "title": snip.get("title", "Untitled"),
                                "description": snip.get("description", ""),
                                "source_url": f"https://www.youtube.com/watch?v={vid}",
                                "thumbnail_url": snip.get("thumbnails", {}).get("high", {}).get("url", ""),
                                "published_at": pub_dt,
                                "source_type": "youtube_api",
                            }
                        )
                    return {"channel_name": "", "videos": videos, "error": ""}
        except Exception as exc:
            logger.warning("YouTube Data API search failed, using RSS fallback: %s", exc)

    return await fetch_channel_rss_videos(youtube_channel_id)
