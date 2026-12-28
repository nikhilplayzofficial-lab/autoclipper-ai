from __future__ import annotations

import json
import logging
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import httpx
import numpy as np

from app.core.config import settings
from app.services.audio_library import CATEGORY_TO_MUSIC, CATEGORY_TO_SFX

logger = logging.getLogger(__name__)

WEIGHTS = {
    "hook": 0.25,
    "engagement": 0.20,
    "emotional": 0.15,
    "storytelling": 0.15,
    "retention": 0.15,
    "quality": 0.10,
}

CATEGORY_KEYWORDS = {
    "aura": ["aura", "respect", "power", "silence", "boss", "legend", "sigma", "dominant", "alpha", "cold", "unstoppable", "mindset", "shant", "aukaat"],
    "motivational": ["dream", "grind", "work", "discipline", "never give up", "success", "goal", "focus", "fear", "win", "mehnat", "sapna", "jeet", "himmat", "start today"],
    "funny": ["funny", "laugh", "joke", "hilarious", "crazy", "bro", "wtf", "oops", "roast", "comedy", "mazaak", "hasna", "bhai", "pagal", "haha"],
    "emotional": ["cry", "love", "mom", "dad", "heart", "pain", "miss", "alone", "lost", "family", "tears", "dil", "maa", "papa", "yaad", "dard"],
    "storytelling": ["story", "happened", "remember", "years ago", "one day", "first time", "when i", "secret", "kahani", "ek din", "pehle", "sach"],
    "interesting_fact": ["fact", "percent", "%", "research", "study", "science", "million", "billion", "actually", "did you know", "reason", "truth", "kya pata"],
}

CATEGORY_TO_STYLE = {
    "aura": "neon_aura",
    "motivational": "viral_bold",
    "funny": "comedy_pop",
    "emotional": "cinematic_gold",
    "storytelling": "minimal_clean",
    "interesting_fact": "viral_bold",
    "energetic": "viral_bold",
}

CATEGORY_TO_GRADE = {
    "aura": "aura_dark",
    "motivational": "cinematic_warm",
    "funny": "vibrant_pop",
    "emotional": "soft_moody",
    "storytelling": "natural_film",
    "interesting_fact": "crisp_clean",
    "energetic": "high_contrast",
}


def compute_weighted_score(
    hook: float,
    engagement: float,
    emotional: float,
    storytelling: float,
    retention: float,
    quality: float,
) -> float:
    total = (
        hook * WEIGHTS["hook"]
        + engagement * WEIGHTS["engagement"]
        + emotional * WEIGHTS["emotional"]
        + storytelling * WEIGHTS["storytelling"]
        + retention * WEIGHTS["retention"]
        + quality * WEIGHTS["quality"]
    )
    return round(float(np.clip(total, 0.0, 100.0)), 1)


def _compute_audio_energy_per_second(video_path: Path, duration: float) -> np.ndarray:
    n_sec = max(1, int(np.ceil(duration)))
    wav_path = settings.storage_path / "temp" / f"{video_path.stem}_energy.wav"
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", str(wav_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
        samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        wav_path.unlink(missing_ok=True)
        if len(samples) < 8000:
            return np.full(n_sec, 0.5)
        rms = np.zeros(n_sec, dtype=np.float32)
        for s in range(n_sec):
            chunk = samples[s * 8000 : (s + 1) * 8000]
            if len(chunk) > 0:
                rms[s] = float(np.sqrt(np.mean(chunk**2)))
        peak = float(np.percentile(rms, 95)) or 1.0
        return np.clip(rms / peak, 0.0, 1.0)
    except Exception as exc:
        logger.debug("Audio energy extraction fallback: %s", exc)
        wav_path.unlink(missing_ok=True)
        return np.full(n_sec, 0.45)


def _get_face_cascade():
    try:
        cls = getattr(cv2, "CascadeClassifier", None) or getattr(getattr(cv2, "objdetect", None), "CascadeClassifier", None)
        if cls is None or not hasattr(cv2, "data"):
            return None
        path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        det = cls(path)
        return det if not det.empty() else None
    except Exception:
        return None


def _compute_visual_metrics(video_path: Path, duration: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sample 1 frame per second to measure motion energy, scene changes, and speaker/face prominence."""
    n_sec = max(1, int(np.ceil(duration)))
    motion = np.zeros(n_sec, dtype=np.float32)
    cuts = np.zeros(n_sec, dtype=np.float32)
    faces = np.zeros(n_sec, dtype=np.float32)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return np.full(n_sec, 0.4), cuts, np.full(n_sec, 0.3)

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    face_cascade = _get_face_cascade()

    prev_gray = None
    for s in range(n_sec):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(s * fps))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        small = cv2.resize(frame, (320, 180))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        if prev_gray is not None:
            diff = cv2.absdiff(gray, prev_gray)
            mean_diff = float(np.mean(diff)) / 255.0
            motion[s] = min(1.0, mean_diff * 5.0)
            if mean_diff > 0.22:
                cuts[s] = 1.0
        prev_gray = gray

        if face_cascade is not None:
            detected = face_cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(26, 26))
            if len(detected) > 0:
                area_ratio = max((w * h) / (320.0 * 180.0) for (_x, _y, w, h) in detected)
                faces[s] = min(1.0, 0.4 + area_ratio * 4.5)
        else:
            # OpenCV 5.x compatible speaker presence heuristic: YCrCb skin-tone cluster + contrast
            ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
            skin = cv2.inRange(ycrcb, np.array([40, 133, 77]), np.array([255, 173, 127]))
            skin_ratio = float(np.count_nonzero(skin)) / (320.0 * 180.0)
            sharpness = min(1.0, float(cv2.Laplacian(gray, cv2.CV_64F).var()) / 400.0)
            if skin_ratio > 0.03:
                faces[s] = min(1.0, 0.35 + skin_ratio * 2.5 + sharpness * 0.2)
            else:
                faces[s] = min(0.55, sharpness * 0.55)

    cap.release()
    return motion, cuts, faces


def _transcript_slice(segments: List[Dict], start: float, end: float) -> str:
    texts = [
        str(seg.get("text", "")).strip()
        for seg in segments
        if float(seg.get("end", 0.0)) > start and float(seg.get("start", 0.0)) < end
    ]
    return " ".join(t for t in texts if t).strip()


def _classify_category(text: str, energy_mean: float, motion_mean: float, peak_ratio: float) -> str:
    low = text.lower()
    best_cat = ""
    best_hits = 0
    for cat, kws in CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in low)
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
    if best_hits >= 1:
        return best_cat
    # Acoustic + visual mood heuristics when transcript has no explicit keywords
    if peak_ratio > 0.72 and motion_mean > 0.45:
        return "energetic"
    if energy_mean > 0.58 and peak_ratio > 0.62:
        return "aura"
    if motion_mean > 0.38:
        return "funny"
    if energy_mean < 0.35:
        return "emotional"
    return "storytelling"


def _deduplicate_candidates(candidates: List[Dict], max_clips: int, min_score: float) -> List[Dict]:
    filtered = [c for c in candidates if c["viral_score"] >= min_score]
    if not filtered and candidates:
        # Keep the top-scoring candidate so users still see the best evaluated moment
        filtered = [max(candidates, key=lambda x: x["viral_score"])]
    filtered.sort(key=lambda x: x["viral_score"], reverse=True)
    selected: List[Dict] = []
    for cand in filtered:
        overlaps = False
        for kept in selected:
            inter = max(0.0, min(cand["end_seconds"], kept["end_seconds"]) - max(cand["start_seconds"], kept["start_seconds"]))
            union = max(cand["end_seconds"], kept["end_seconds"]) - min(cand["start_seconds"], kept["start_seconds"])
            if union > 0 and (inter / union) > 0.25:
                overlaps = True
                break
        if not overlaps:
            selected.append(cand)
        if len(selected) >= max_clips:
            break
    selected.sort(key=lambda x: x["start_seconds"])
    return selected


def _build_sfx_events(category: str, duration: float, peak_offset: float) -> List[Dict[str, Any]]:
    sfx_slugs = CATEGORY_TO_SFX.get(category, ["sfx_whoosh"])
    events: List[Dict[str, Any]] = []
    # Opening transition cue
    if "sfx_whoosh" in sfx_slugs:
        events.append({"slug": "sfx_whoosh", "offset_seconds": 0.05, "volume": 0.35, "reason": "Opening hook transition"})
    elif "sfx_riser" in sfx_slugs:
        events.append({"slug": "sfx_riser", "offset_seconds": 0.0, "volume": 0.28, "reason": "Hook anticipation build"})
    # Peak impact cue synced with strongest moment
    hit_offset = round(float(np.clip(peak_offset, 1.8, max(2.2, duration - 1.5))), 2)
    for slug in sfx_slugs:
        if slug not in ("sfx_whoosh", "sfx_riser"):
            events.append({"slug": slug, "offset_seconds": hit_offset, "volume": 0.42, "reason": f"Synced to {category} peak moment"})
            break
    return events


def _analyze_with_llm(
    video_title: str,
    duration: float,
    segments: List[Dict],
    max_clips: int,
    min_score: float,
) -> List[Dict] | None:
    if not segments:
        return None
    if not (settings.gemini_api_key or settings.openai_api_key):
        return None

    transcript_lines = []
    for seg in segments[:260]:
        transcript_lines.append(f"[{float(seg['start']):.1f}-{float(seg['end']):.1f}] {seg['text']}")
    transcript_block = "\n".join(transcript_lines)

    prompt = f"""You are an elite viral short-form video strategist and editor for Instagram Reels and YouTube Shorts.
Video title: {video_title}
Video duration: {duration:.1f} seconds

Analyze this timestamped transcript and select up to {max_clips} strongest standalone viral moments ({settings.clip_min_seconds}s to {settings.clip_max_seconds}s each).
Prioritize:
- First 1-3 seconds MUST have a strong hook (unexpected claim, curiosity question, dramatic reaction, strong opener).
- Avoid segments requiring long prior context.
- Avoid overlapping duplicate moments.
- Understand English, Hindi, and Hinglish nuances.

Score each clip 0-100 on:
- score_hook (25% weight)
- score_engagement (20% weight)
- score_emotional (15% weight)
- score_storytelling (15% weight)
- score_retention (15% weight)
- score_quality (10% weight)

Allowed categories: aura, motivational, funny, emotional, storytelling, interesting_fact, energetic

Return ONLY valid JSON with key "clips":
{{
  "clips": [
    {{
      "start_seconds": 12.0,
      "end_seconds": 40.5,
      "category": "aura",
      "hook_text": "Exact strong opening line (max 10 words)",
      "reasoning": "Why this moment grabs attention and performs well",
      "score_hook": 88,
      "score_engagement": 84,
      "score_emotional": 76,
      "score_storytelling": 80,
      "score_retention": 86,
      "score_quality": 82,
      "peak_offset_seconds": 6.5
    }}
  ]
}}

Transcript:
{transcript_block}
"""

    try:
        raw_json = ""
        engine = ""
        if settings.gemini_api_key:
            engine = f"gemini:{settings.gemini_model}"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
            }
            r = httpx.post(url, json=body, timeout=60.0)
            if r.status_code == 200:
                raw_json = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            else:
                logger.warning("Gemini analysis failed HTTP %s: %s", r.status_code, r.text[:200])
        elif settings.openai_api_key:
            engine = f"openai:{settings.openai_model}"
            r = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=60.0,
            )
            if r.status_code == 200:
                raw_json = r.json()["choices"][0]["message"]["content"]
            else:
                logger.warning("OpenAI analysis failed HTTP %s: %s", r.status_code, r.text[:200])

        if not raw_json:
            return None

        data = json.loads(raw_json)
        results = []
        for item in data.get("clips", []):
            st = max(0.0, min(duration - 5.0, float(item["start_seconds"])))
            et = max(st + 6.0, min(duration, float(item["end_seconds"])))
            dur = round(et - st, 2)
            cat = str(item.get("category", "energetic")).lower()
            if cat not in CATEGORY_TO_MUSIC:
                cat = "energetic"
            sh = float(item.get("score_hook", 75))
            se = float(item.get("score_engagement", 72))
            sem = float(item.get("score_emotional", 70))
            ss = float(item.get("score_storytelling", 70))
            sr = float(item.get("score_retention", 74))
            sq = float(item.get("score_quality", 78))
            total = compute_weighted_score(sh, se, sem, ss, sr, sq)
            excerpt = _transcript_slice(segments, st, et)
            peak_off = float(item.get("peak_offset_seconds", dur * 0.35))
            results.append(
                {
                    "start_seconds": round(st, 2),
                    "end_seconds": round(et, 2),
                    "duration_seconds": dur,
                    "viral_score": total,
                    "score_hook": round(sh, 1),
                    "score_engagement": round(se, 1),
                    "score_emotional": round(sem, 1),
                    "score_storytelling": round(ss, 1),
                    "score_retention": round(sr, 1),
                    "score_quality": round(sq, 1),
                    "analysis_engine": engine,
                    "category": cat,
                    "hook_text": str(item.get("hook_text", ""))[:120],
                    "reasoning": str(item.get("reasoning", "")),
                    "transcript_excerpt": excerpt,
                    "subtitle_style": CATEGORY_TO_STYLE.get(cat, "viral_bold"),
                    "music_asset_slug": CATEGORY_TO_MUSIC.get(cat, "energetic_drive"),
                    "color_grade": CATEGORY_TO_GRADE.get(cat, "cinematic_warm"),
                    "sfx_events": _build_sfx_events(cat, dur, peak_off),
                }
            )
        return _deduplicate_candidates(results, max_clips, min_score)
    except Exception as exc:
        logger.warning("LLM viral analysis failed, falling back to local signal engine: %s", exc)
        return None


def analyze_video_moments(
    video_path: Path,
    video_title: str,
    duration: float,
    segments: List[Dict],
    max_clips: int | None = None,
    min_score: float | None = None,
) -> List[Dict]:
    """
    Detect viral moments using LLM semantic analysis when an API key is configured,
    otherwise via real acoustic energy + OpenCV visual motion/cut/face tracking analysis.
    """
    max_c = max_clips or settings.max_clips_per_video
    min_s = float(min_score if min_score is not None else settings.min_clip_score)

    llm_clips = _analyze_with_llm(video_title, duration, segments, max_c, min_s)
    if llm_clips:
        return llm_clips

    # --- Real Local Signal + Computer Vision Analysis ---
    energy = _compute_audio_energy_per_second(video_path, duration)
    motion, cuts, faces = _compute_visual_metrics(video_path, duration)
    n_sec = len(energy)

    # Determine adaptive clip length based on source length
    if duration <= 28:
        win = max(6, int(duration))
        stride = max(4, win)
    elif duration <= 65:
        win = min(settings.clip_max_seconds, max(12, int(duration * 0.6)))
        stride = max(6, win // 2)
    else:
        win = min(settings.clip_max_seconds, max(18, settings.clip_min_seconds + 16))
        stride = max(8, win // 2)

    candidates: List[Dict] = []
    starts = list(range(0, max(1, int(duration) - win + 1), stride))
    if not starts:
        starts = [0]

    for st_i in starts:
        et_i = min(n_sec, st_i + win)
        st = float(st_i)
        et = min(duration, float(et_i))
        if et - st < min(6.0, duration):
            continue
        dur = round(et - st, 2)

        e_slice = energy[st_i:et_i]
        m_slice = motion[st_i:et_i]
        c_slice = cuts[st_i:et_i]
        f_slice = faces[st_i:et_i]

        opening_e = float(np.mean(e_slice[: min(3, len(e_slice))]))
        opening_m = float(np.mean(m_slice[: min(3, len(m_slice))]))
        e_mean = float(np.mean(e_slice))
        e_std = float(np.std(e_slice))
        e_peak = float(np.max(e_slice))
        m_mean = float(np.mean(m_slice))
        cut_density = float(np.sum(c_slice)) / max(1.0, dur)
        face_ratio = float(np.mean(f_slice))
        peak_offset = float(np.argmax(e_slice))

        excerpt = _transcript_slice(segments, st, et)
        word_count = len(excerpt.split())
        hook_text = ""
        if excerpt:
            first_sent = excerpt.split(".")[0].split("?")[0].strip()
            hook_text = " ".join(first_sent.split()[:10])
        else:
            hook_text = f"Highlight at {int(st // 60)}:{int(st % 60):02d}"

        cat = _classify_category(f"{video_title} {excerpt}", e_mean, m_mean, e_peak)
        has_question_hook = "?" in (excerpt[:90] if excerpt else "")
        kw_bonus = 8.0 if any(kw in excerpt.lower() for kws in CATEGORY_KEYWORDS.values() for kw in kws) else 0.0

        score_hook = np.clip(48 + opening_e * 28 + opening_m * 16 + (10 if has_question_hook else 0) + kw_bonus * 0.6, 35, 96)
        score_engagement = np.clip(46 + e_std * 55 + cut_density * 45 + m_mean * 18 + (6 if word_count >= 18 else 0), 35, 95)
        score_emotional = np.clip(45 + e_peak * 28 + face_ratio * 22 + (10 if cat in ("emotional", "aura", "motivational") else 0), 35, 95)
        score_storytelling = np.clip(48 + min(22, word_count * 0.45) + (14 if 15 <= dur <= 48 else 6) + (8 if cat == "storytelling" else 0), 38, 93)
        score_retention = np.clip(48 + (1.0 - abs(e_mean - 0.55)) * 22 + cut_density * 35 + opening_e * 15, 38, 95)
        score_quality = np.clip(58 + face_ratio * 24 + (14 if e_peak > 0.25 else 0), 45, 96)

        total = compute_weighted_score(
            score_hook, score_engagement, score_emotional, score_storytelling, score_retention, score_quality
        )

        reasons = []
        if opening_e > 0.55:
            reasons.append("Strong opening audio energy in the first 3s")
        if face_ratio > 0.35:
            reasons.append("Clear speaker/face framing suitable for 9:16 crop")
        if cut_density > 0.08:
            reasons.append("Dynamic visual pacing with scene transitions")
        if e_std > 0.16:
            reasons.append("High vocal contrast and peak moment intensity")
        if kw_bonus > 0:
            reasons.append(f"Matched {cat.replace('_', ' ')} high-retention keywords")
        if not reasons:
            reasons.append("Balanced pacing and clean audio-visual window selected by signal analyzer")

        candidates.append(
            {
                "start_seconds": round(st, 2),
                "end_seconds": round(et, 2),
                "duration_seconds": dur,
                "viral_score": total,
                "score_hook": round(float(score_hook), 1),
                "score_engagement": round(float(score_engagement), 1),
                "score_emotional": round(float(score_emotional), 1),
                "score_storytelling": round(float(score_storytelling), 1),
                "score_retention": round(float(score_retention), 1),
                "score_quality": round(float(score_quality), 1),
                "analysis_engine": "local_signal_engine",
                "category": cat,
                "hook_text": hook_text[:120],
                "reasoning": ". ".join(reasons) + ".",
                "transcript_excerpt": excerpt,
                "subtitle_style": CATEGORY_TO_STYLE.get(cat, "viral_bold"),
                "music_asset_slug": CATEGORY_TO_MUSIC.get(cat, "energetic_drive"),
                "color_grade": CATEGORY_TO_GRADE.get(cat, "cinematic_warm"),
                "sfx_events": _build_sfx_events(cat, dur, peak_offset),
            }
        )

    return _deduplicate_candidates(candidates, max_c, min_s)
