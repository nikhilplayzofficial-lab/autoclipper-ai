from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

CATEGORY_HASHTAGS = {
    "aura": ["#aura", "#mindset", "#confidence", "#reels", "#shorts", "#viral"],
    "motivational": ["#motivation", "#discipline", "#growth", "#success", "#reels", "#shorts"],
    "funny": ["#comedy", "#funny", "#relatable", "#viral", "#reels", "#shorts"],
    "emotional": ["#emotional", "#heartfelt", "#story", "#deep", "#reels", "#shorts"],
    "storytelling": ["#storytime", "#storytelling", "#real", "#podcast", "#reels", "#shorts"],
    "interesting_fact": ["#facts", "#didyouknow", "#learning", "#insights", "#reels", "#shorts"],
    "energetic": ["#viral", "#trending", "#energy", "#clips", "#reels", "#shorts"],
}

POSTING_CATEGORY_MAP = {
    "aura": "Lifestyle & Mindset",
    "motivational": "Education & Motivation",
    "funny": "Comedy & Entertainment",
    "emotional": "People & Stories",
    "storytelling": "People & Stories",
    "interesting_fact": "Science & Facts",
    "energetic": "Entertainment",
}


def generate_clip_metadata(
    source_title: str,
    channel_name: str,
    category: str,
    hook_text: str,
    transcript_excerpt: str,
    viral_score: float,
) -> Dict[str, Any]:
    """
    Generate accurate, engaging non-clickbait viral metadata for Reels and YouTube Shorts.
    Uses Gemini/OpenAI when configured, or grounded template generation when offline.
    """
    prompt = f"""Generate engaging, accurate, non-misleading metadata for a short-form vertical video clip (Instagram Reels & YouTube Shorts).
Source video title: {source_title}
Source channel: {channel_name}
Category: {category}
Hook line: {hook_text}
Transcript excerpt: {transcript_excerpt[:1000]}

Return ONLY valid JSON:
{{
  "generated_title": "Punchy headline (max 65 chars)",
  "youtube_title": "SEO-friendly YouTube Shorts title with #Shorts (max 95 chars)",
  "instagram_caption": "Engaging 2-line caption with call-to-action question",
  "description": "Concise accurate description referencing the clip",
  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5", "#tag6"],
  "posting_category": "Category name"
}}"""

    if settings.gemini_api_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
            r = httpx.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
                },
                timeout=30.0,
            )
            if r.status_code == 200:
                data = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                return _sanitize_metadata(data, category)
        except Exception as exc:
            logger.warning("Gemini metadata generation failed: %s", exc)

    if settings.openai_api_key:
        try:
            r = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "response_format": {"type": "json_object"},
                    "temperature": 0.4,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=30.0,
            )
            if r.status_code == 200:
                data = json.loads(r.json()["choices"][0]["message"]["content"])
                return _sanitize_metadata(data, category)
        except Exception as exc:
            logger.warning("OpenAI metadata generation failed: %s", exc)

    # Grounded local metadata generator
    clean_hook = re.sub(r"\s+", " ", (hook_text or source_title)).strip(" .,-")
    if len(clean_hook) > 58:
        clean_hook = clean_hook[:55].rstrip() + "..."
    label = category.replace("_", " ").title()
    gen_title = clean_hook if clean_hook and not clean_hook.startswith("Highlight at") else f"{source_title[:46]} — {label} Moment"
    yt_title = f"{gen_title[:84]} #Shorts"
    tags = list(CATEGORY_HASHTAGS.get(category, CATEGORY_HASHTAGS["energetic"]))
    if channel_name:
        ch_tag = "#" + re.sub(r"[^a-zA-Z0-9]", "", channel_name.lower())[:20]
        if len(ch_tag) > 2 and ch_tag not in tags:
            tags.append(ch_tag)
    excerpt_line = (transcript_excerpt[:160].strip() + "...") if len(transcript_excerpt) > 160 else transcript_excerpt.strip()
    caption = f"{gen_title}\n" + (f"\"{excerpt_line}\"\n\n" if excerpt_line else "\n") + "What do you think? Drop your take below."
    desc = f"Key {label.lower()} moment from {source_title}" + (f" by {channel_name}." if channel_name else ".")

    return {
        "generated_title": gen_title[:120],
        "youtube_title": yt_title[:100],
        "instagram_caption": caption,
        "description": desc,
        "hashtags": tags[:8],
        "posting_category": POSTING_CATEGORY_MAP.get(category, "Entertainment"),
    }


def _sanitize_metadata(data: Dict[str, Any], category: str) -> Dict[str, Any]:
    tags: List[str] = []
    for raw in data.get("hashtags", []):
        t = str(raw).strip()
        if not t:
            continue
        if not t.startswith("#"):
            t = "#" + re.sub(r"[^a-zA-Z0-9_]", "", t)
        tags.append(t)
    if not tags:
        tags = list(CATEGORY_HASHTAGS.get(category, CATEGORY_HASHTAGS["energetic"]))
    yt_t = str(data.get("youtube_title", "")).strip()
    gen_t = str(data.get("generated_title", "Featured Highlight")).strip()
    if not yt_t:
        yt_t = f"{gen_t[:84]} #Shorts"
    return {
        "generated_title": gen_t[:120],
        "youtube_title": yt_t[:100],
        "instagram_caption": str(data.get("instagram_caption", gen_t)),
        "description": str(data.get("description", gen_t)),
        "hashtags": tags[:10],
        "posting_category": str(data.get("posting_category", POSTING_CATEGORY_MAP.get(category, "Entertainment"))),
    }
