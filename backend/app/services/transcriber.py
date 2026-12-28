from __future__ import annotations

import base64
import json
import logging
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def extract_audio_wav(video_path: Path, output_wav: Path, sample_rate: int = 16000) -> Path:
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-c:a", "pcm_s16le", str(output_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_wav


def parse_plain_or_srt_transcript(text: str, total_duration: float) -> List[Dict]:
    """Parse SRT/VTT cues or evenly pace plain text sentences across the video duration."""
    cleaned = text.strip()
    if not cleaned:
        return []

    # SRT/VTT timestamp cue parser
    cue_re = re.compile(
        r"(?:(\d{2}):)?(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})[,.](\d{3})\s*\n(.+?)(?=\n\s*\n|\Z)",
        re.S,
    )
    matches = list(cue_re.finditer(cleaned))
    if matches:
        segments: List[Dict] = []
        for m in matches:
            h1, m1, s1, ms1 = int(m.group(1) or 0), int(m.group(2)), int(m.group(3)), int(m.group(4))
            h2, m2, s2, ms2 = int(m.group(5) or 0), int(m.group(6)), int(m.group(7)), int(m.group(8))
            st = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
            et = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
            cue_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(9))).strip()
            if cue_text and et > st:
                toks = cue_text.split()
                step = (et - st) / max(1, len(toks))
                words = [{"word": tok, "start": round(st + i * step, 3), "end": round(st + (i + 1) * step, 3)} for i, tok in enumerate(toks)]
                segments.append({"start": round(st, 3), "end": round(et, 3), "text": cue_text, "words": words})
        if segments:
            return segments

    # Plain text fallback — split into natural sentences and distribute across duration
    parts = [p.strip() for p in re.split(r"(?<=[.!?।])\s+|\n+", cleaned) if p.strip()]
    if not parts:
        return []
    total_words = sum(max(1, len(p.split())) for p in parts)
    cur = 0.0
    segments = []
    dur = max(1.0, total_duration)
    for part in parts:
        toks = part.split()
        seg_dur = dur * (max(1, len(toks)) / total_words)
        st = cur
        et = min(dur, cur + seg_dur)
        cur = et
        step = (et - st) / max(1, len(toks))
        words = [{"word": tok, "start": round(st + i * step, 3), "end": round(st + (i + 1) * step, 3)} for i, tok in enumerate(toks)]
        segments.append({"start": round(st, 3), "end": round(et, 3), "text": part, "words": words})
    return segments


def _transcribe_with_openai(audio_path: Path, language: str = "auto") -> List[Dict]:
    if not settings.openai_api_key:
        return []
    try:
        with audio_path.open("rb") as f:
            data = {
                "model": "whisper-1",
                "response_format": "verbose_json",
                "timestamp_granularities[]": ["word", "segment"],
            }
            if language and language not in ("auto", "hinglish"):
                data["language"] = language
            r = httpx.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                data=data,
                files={"file": (audio_path.name, f, "audio/wav")},
                timeout=120.0,
            )
        if r.status_code != 200:
            logger.warning("OpenAI Whisper HTTP %s: %s", r.status_code, r.text[:200])
            return []
        payload = r.json()
        raw_words = payload.get("words") or []
        raw_segs = payload.get("segments") or []
        segments: List[Dict] = []
        for seg in raw_segs:
            st, et = float(seg["start"]), float(seg["end"])
            seg_words = [
                {"word": w["word"], "start": float(w["start"]), "end": float(w["end"])}
                for w in raw_words
                if float(w["start"]) >= st - 0.15 and float(w["end"]) <= et + 0.15
            ]
            segments.append({"start": st, "end": et, "text": seg["text"].strip(), "words": seg_words})
        return segments
    except Exception as exc:
        logger.warning("OpenAI Whisper transcription failed: %s", exc)
        return []


def _transcribe_with_gemini(audio_path: Path, language: str = "auto") -> List[Dict]:
    if not settings.gemini_api_key:
        return []
    try:
        # Keep inline audio small (< 18MB)
        audio_bytes = audio_path.read_bytes()
        if len(audio_bytes) > 18 * 1024 * 1024:
            return []
        b64 = base64.b64encode(audio_bytes).decode("ascii")
        prompt = (
            "Transcribe this audio accurately with timestamps. Language hint: "
            f"{language} (supports English, Hindi, and Hinglish; preserve Hinglish in Latin script if spoken mixed). "
            'Return ONLY valid JSON: {"segments": [{"start": 0.0, "end": 3.5, "text": "..."}]}.'
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": "audio/wav", "data": b64}},
                    ]
                }
            ],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        }
        r = httpx.post(url, json=body, timeout=120.0)
        if r.status_code != 200:
            logger.warning("Gemini transcription HTTP %s: %s", r.status_code, r.text[:200])
            return []
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        out: List[Dict] = []
        for seg in parsed.get("segments", []):
            st, et = float(seg.get("start", 0.0)), float(seg.get("end", 0.0))
            txt = str(seg.get("text", "")).strip()
            if txt and et > st:
                toks = txt.split()
                step = (et - st) / max(1, len(toks))
                words = [{"word": tok, "start": round(st + i * step, 3), "end": round(st + (i + 1) * step, 3)} for i, tok in enumerate(toks)]
                out.append({"start": round(st, 3), "end": round(et, 3), "text": txt, "words": words})
        return out
    except Exception as exc:
        logger.warning("Gemini transcription failed: %s", exc)
        return []


def _transcribe_with_faster_whisper(audio_path: Path, language: str = "auto") -> List[Dict]:
    if not settings.whisper_enabled:
        return []
    try:
        from faster_whisper import WhisperModel  # type: ignore

        model = WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")
        lang_arg = None if language in ("auto", "hinglish") else language
        segs, _info = model.transcribe(str(audio_path), language=lang_arg, word_timestamps=True)
        out: List[Dict] = []
        for s in segs:
            words = [
                {"word": w.word.strip(), "start": round(float(w.start), 3), "end": round(float(w.end), 3)}
                for w in (s.words or [])
                if w.word.strip()
            ]
            out.append({"start": round(float(s.start), 3), "end": round(float(s.end), 3), "text": s.text.strip(), "words": words})
        return out
    except Exception as exc:
        logger.warning("Local faster-whisper unavailable/failed: %s", exc)
        return []


def transcribe_video(
    video_path: Path,
    total_duration: float,
    language: str = "auto",
    existing_transcript: List[Dict] | None = None,
) -> Tuple[List[Dict], str]:
    """
    Transcribe speech using best available configured engine.
    Returns (segments, engine_name). Never fabricates fake speech text.
    """
    if existing_transcript:
        return existing_transcript, "provided_transcript"

    wav_path = settings.storage_path / "temp" / f"{video_path.stem}_16k.wav"
    has_audio = False
    try:
        extract_audio_wav(video_path, wav_path)
        has_audio = wav_path.exists() and wav_path.stat().st_size > 1000
    except Exception as exc:
        logger.info("No extractable audio track in %s: %s", video_path.name, exc)

    if has_audio:
        if settings.openai_api_key:
            segs = _transcribe_with_openai(wav_path, language)
            if segs:
                wav_path.unlink(missing_ok=True)
                return segs, "openai_whisper"
        if settings.gemini_api_key:
            segs = _transcribe_with_gemini(wav_path, language)
            if segs:
                wav_path.unlink(missing_ok=True)
                return segs, "gemini_audio"
        if settings.whisper_enabled:
            segs = _transcribe_with_faster_whisper(wav_path, language)
            if segs:
                wav_path.unlink(missing_ok=True)
                return segs, "faster_whisper"
        wav_path.unlink(missing_ok=True)

    return [], "no_stt_configured"
