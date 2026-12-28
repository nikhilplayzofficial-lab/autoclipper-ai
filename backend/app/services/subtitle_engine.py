from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List

# ASS colors are &HAABBGGRR&
SUBTITLE_STYLES: Dict[str, Dict] = {
    "viral_bold": {
        "label": "Viral Bold",
        "font": "DejaVu Sans",
        "size": 74,
        "primary": "&H00FFFFFF&",       # White
        "highlight": "&H0000D4FF&",     # Warm Gold/Amber (&H00BBGGRR&)
        "outline": "&H00000000&",
        "back": "&H80000000&",
        "outline_w": 6,
        "shadow": 3,
        "bold": -1,
        "margin_v": 340,
        "uppercase": True,
    },
    "neon_aura": {
        "label": "Aura Emerald",
        "font": "DejaVu Sans",
        "size": 72,
        "primary": "&H00F4F4F5&",
        "highlight": "&H0081B910&",     # Emerald #10b981 -> BGR 81b910
        "outline": "&H0009090B&",
        "back": "&H90000000&",
        "outline_w": 5,
        "shadow": 4,
        "bold": -1,
        "margin_v": 350,
        "uppercase": True,
    },
    "minimal_clean": {
        "label": "Minimal Clean",
        "font": "DejaVu Sans",
        "size": 58,
        "primary": "&H00FFFFFF&",
        "highlight": "&H00F8BD38&",     # Sky #38bdf8 -> BGR f8bd38
        "outline": "&H0018181B&",
        "back": "&H66000000&",
        "outline_w": 3,
        "shadow": 2,
        "bold": 0,
        "margin_v": 330,
        "uppercase": False,
    },
    "comedy_pop": {
        "label": "Comedy Pop",
        "font": "DejaVu Sans",
        "size": 76,
        "primary": "&H00FFFFFF&",
        "highlight": "&H000B9EF5&",     # Bright amber-yellow #f59e0b -> BGR 0b9ef5
        "outline": "&H00000000&",
        "back": "&H00000000&",
        "outline_w": 7,
        "shadow": 3,
        "bold": -1,
        "margin_v": 360,
        "uppercase": True,
    },
    "cinematic_gold": {
        "label": "Cinematic Gold",
        "font": "DejaVu Sans",
        "size": 66,
        "primary": "&H00EAEAEA&",
        "highlight": "&H004DC8FF&",     # Soft Gold
        "outline": "&H000A0A0A&",
        "back": "&H77000000&",
        "outline_w": 4,
        "shadow": 3,
        "bold": -1,
        "margin_v": 340,
        "uppercase": False,
    },
}

IMPORTANT_WORDS = {
    # English high-impact words
    "never", "always", "secret", "shocking", "truth", "money", "mistake", "power",
    "focus", "fear", "respect", "win", "lose", "million", "billion", "crazy",
    "insane", "life", "mindset", "stop", "listen", "remember", "broken", "best",
    "worst", "real", "legend", "aura", "sigma", "boss", "love", "pain", "dream",
    # Hinglish / Hindi transliterated high-impact words
    "bhai", "sach", "paisa", "zindagi", "kabhi", "hamesha", "khatarnak", "mast",
    "bawaal", "suno", "yaad", "sapna", "mehnat", "darr", "himmat", "jeet", "haar",
    "asli", "galat", "sahi", "bada", "kuch", "sabse", "dil", "dimag", "waqt",
}


def _fmt_ass_time(seconds: float) -> str:
    s = max(0.0, seconds)
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = int(s % 60)
    cs = int(round((s - int(s)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{sec:02d}.{cs:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ").strip()


def _is_emphasis_word(word: str) -> bool:
    clean = re.sub(r"[^a-zA-Z0-9\u0900-\u097F]", "", word).lower()
    if clean in IMPORTANT_WORDS:
        return True
    if any(ch.isdigit() for ch in clean):
        return True
    if len(clean) >= 9:
        return True
    return False


def build_ass_subtitles(
    segments: List[Dict],
    clip_start: float,
    clip_end: float,
    output_path: Path,
    style_key: str = "viral_bold",
    hook_banner: str = "",
) -> Path:
    """
    Generate animated word-by-word ASS subtitles clipped and shifted to [0, duration].
    Keeps text safely inside Reels/Shorts UI safe zones (margin_v >= 330px on 1080x1920).
    """
    style = SUBTITLE_STYLES.get(style_key, SUBTITLE_STYLES["viral_bold"])
    clip_dur = max(1.0, clip_end - clip_start)

    header = f"""[Script Info]
Title: AutoClipper AI Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style['font']},{style['size']},{style['primary']},{style['highlight']},{style['outline']},{style['back']},{style['bold']},0,0,0,100,100,1,0,1,{style['outline_w']},{style['shadow']},2,95,120,{style['margin_v']},1
Style: HookBanner,{style['font']},52,&H00FFFFFF&,{style['highlight']},&H00000000&,&HAA000000&,-1,0,0,0,100,100,1,0,3,18,0,8,90,90,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: List[str] = []

    # Optional crisp opening hook banner (first 2.6 seconds, top safe zone)
    if hook_banner and hook_banner.strip():
        raw_b = _escape_ass(hook_banner.strip())
        if len(raw_b) > 48:
            trimmed = raw_b[:48].rsplit(" ", 1)[0].rstrip(" ,.;:-")
            raw_b = (trimmed or raw_b[:48]) + "..."
        banner_txt = raw_b.upper() if style["uppercase"] else raw_b
        end_b = min(2.6, clip_dur)
        events.append(
            f"Dialogue: 2,{_fmt_ass_time(0.0)},{_fmt_ass_time(end_b)},HookBanner,,0,0,0,,"
            f"{{\\fad(120,250)}}{banner_txt}"
        )

    # Collect word-level cues within clip window
    words: List[Dict] = []
    for seg in segments:
        seg_start = float(seg.get("start", 0.0))
        seg_end = float(seg.get("end", 0.0))
        if seg_end <= clip_start or seg_start >= clip_end:
            continue
        seg_words = seg.get("words")
        if seg_words:
            for w in seg_words:
                ws = max(clip_start, float(w.get("start", seg_start)))
                we = min(clip_end, float(w.get("end", seg_end)))
                wt = str(w.get("word", "")).strip()
                if wt and we > ws:
                    words.append({"word": wt, "start": ws - clip_start, "end": we - clip_start})
        else:
            raw_tokens = [tok for tok in str(seg.get("text", "")).strip().split() if tok]
            if not raw_tokens:
                continue
            ov_s = max(clip_start, seg_start)
            ov_e = min(clip_end, seg_end)
            if ov_e <= ov_s:
                continue
            step = (ov_e - ov_s) / len(raw_tokens)
            for idx, tok in enumerate(raw_tokens):
                words.append(
                    {
                        "word": tok,
                        "start": (ov_s + idx * step) - clip_start,
                        "end": (ov_s + (idx + 1) * step) - clip_start,
                    }
                )

    # Group into punchy 3-4 word vertical chunks & emit animated word-by-word highlight events
    chunk_size = 3
    for i in range(0, len(words), chunk_size):
        chunk = words[i : i + chunk_size]
        if not chunk:
            continue
        for active_idx, active_w in enumerate(chunk):
            st = max(0.0, active_w["start"])
            et = max(st + 0.12, active_w["end"])
            # Prevent overlapping next event in chunk
            if active_idx + 1 < len(chunk):
                et = min(et, max(st + 0.10, chunk[active_idx + 1]["start"]))
            rendered_parts = []
            for j, item in enumerate(chunk):
                tok = _escape_ass(item["word"])
                if style["uppercase"]:
                    tok = tok.upper()
                if j == active_idx:
                    color = style["highlight"]
                    scale = 116 if _is_emphasis_word(item["word"]) else 110
                    rendered_parts.append(f"{{\\c{color}\\fscx{scale}\\fscy{scale}}}{tok}{{\\r}}")
                elif _is_emphasis_word(item["word"]):
                    rendered_parts.append(f"{{\\c{style['highlight']}}}{tok}{{\\r}}")
                else:
                    rendered_parts.append(tok)
            line_text = " ".join(rendered_parts)
            events.append(
                f"Dialogue: 1,{_fmt_ass_time(st)},{_fmt_ass_time(et)},Default,,0,0,0,,{line_text}"
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return output_path


def list_subtitle_styles() -> List[Dict]:
    return [
        {"key": k, "label": v["label"], "uppercase": v["uppercase"]}
        for k, v in SUBTITLE_STYLES.items()
    ]
