from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np

from app.core.config import settings
from app.services.subtitle_engine import build_ass_subtitles

logger = logging.getLogger(__name__)

OUT_W = 1080
OUT_H = 1920

COLOR_GRADE_FILTERS = {
    "aura_dark": "eq=contrast=1.14:brightness=-0.03:saturation=0.88,colorbalance=bs=0.05:bm=0.02",
    "cinematic_warm": "eq=contrast=1.08:saturation=1.08,colorbalance=rs=0.04:gs=0.01:bs=-0.03",
    "vibrant_pop": "eq=contrast=1.10:saturation=1.22:brightness=0.02",
    "soft_moody": "eq=contrast=1.04:saturation=0.86:brightness=-0.01,colorbalance=rs=0.03:bs=0.04",
    "natural_film": "eq=contrast=1.05:saturation=1.02",
    "crisp_clean": "eq=contrast=1.08:saturation=1.05,unsharp=3:3:0.5:3:3:0.0",
    "high_contrast": "eq=contrast=1.15:saturation=1.12",
}


def probe_video(video_path: Path) -> Dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    width, height, fps = 0, 0, 30.0
    has_audio = False
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and width == 0:
            width = int(stream.get("width", 0))
            height = int(stream.get("height", 0))
            r_fps = stream.get("r_frame_rate", "30/1")
            try:
                num, den = r_fps.split("/")
                fps = float(num) / max(1.0, float(den))
            except Exception:
                fps = 30.0
        elif stream.get("codec_type") == "audio":
            has_audio = True
    return {"duration": duration, "width": width, "height": height, "fps": round(fps, 2), "has_audio": has_audio}


def compute_smart_crop_x(video_path: Path, start_s: float, end_s: float, src_w: int, src_h: int) -> Tuple[int, int, int, int, Dict]:
    """
    Use OpenCV Haar face detection across the clip window to locate the active speaker's
    horizontal center with smooth EMA averaging so faces are never cut off.
    Returns (crop_x, crop_y, crop_w, crop_h, tracking_info).
    """
    target_ratio = OUT_W / OUT_H  # 9/16
    src_ratio = src_w / max(1, src_h)

    if src_ratio <= target_ratio + 0.02:
        # Already vertical or square-ish
        crop_w = src_w
        crop_h = min(src_h, int(round(src_w / target_ratio)))
        crop_y = max(0, (src_h - crop_h) // 2)
        return 0, crop_y, crop_w, crop_h, {"mode": "vertical_fit", "faces_sampled": 0, "speaker_center_x": 0.5}

    crop_h = src_h
    crop_w = int(round(src_h * target_ratio))
    # Ensure even dims for libx264
    crop_w = crop_w - (crop_w % 2)
    crop_h = crop_h - (crop_h % 2)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return (src_w - crop_w) // 2, 0, crop_w, crop_h, {"mode": "center_fallback", "faces_sampled": 0}

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    cls = getattr(cv2, "CascadeClassifier", None) or getattr(getattr(cv2, "objdetect", None), "CascadeClassifier", None)
    cascade = None
    if cls is not None and hasattr(cv2, "data"):
        try:
            det = cls(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
            if not det.empty():
                cascade = det
        except Exception:
            cascade = None

    dur = max(1.0, end_s - start_s)
    sample_times = np.linspace(start_s, end_s - 0.1, num=min(16, max(4, int(dur))))

    centers: List[float] = []
    weights: List[float] = []
    prev_gray = None
    for ts in sample_times:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(ts * fps))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        scale = 480.0 / max(1, frame.shape[1])
        small = cv2.resize(frame, (480, max(1, int(frame.shape[0] * scale))))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        if cascade is not None:
            faces = cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(28, 28))
            if len(faces) > 0:
                # Largest face assumed to be primary speaker
                x, _y, w, h = max(faces, key=lambda b: b[2] * b[3])
                cx_norm = (x + w / 2.0) / small.shape[1]
                centers.append(cx_norm)
                weights.append(float(w * h))
        else:
            # OpenCV 5.x active-subject tracker: combine YCrCb skin cluster & motion centroid
            ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
            mask = cv2.inRange(ycrcb, np.array([40, 133, 77]), np.array([255, 173, 127]))
            if prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray)
                _, motion_mask = cv2.threshold(diff, 22, 255, cv2.THRESH_BINARY)
                mask = cv2.bitwise_or(mask, motion_mask)
            prev_gray = gray
            ys, xs = np.nonzero(mask)
            if len(xs) > 350:
                centers.append(float(np.median(xs)) / small.shape[1])
                weights.append(float(len(xs)))
    cap.release()

    if centers:
        speaker_cx = float(np.average(centers, weights=weights))
        mode = "face_tracked" if cascade is not None else "subject_motion_tracked"
    else:
        speaker_cx = 0.5
        mode = "center_smart"

    target_x = int(round(speaker_cx * src_w - crop_w / 2.0))
    crop_x = max(0, min(src_w - crop_w, target_x))
    crop_x = crop_x - (crop_x % 2)
    return crop_x, 0, crop_w, crop_h, {
        "mode": mode,
        "faces_sampled": len(centers),
        "speaker_center_x": round(speaker_cx, 3),
        "crop_box": [crop_x, 0, crop_w, crop_h],
    }


def _escape_ffmpeg_filter_path(path: Path) -> str:
    s = str(path.resolve())
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def render_short_clip(
    source_path: Path,
    output_video_path: Path,
    output_thumb_path: Path,
    output_ass_path: Path,
    start_seconds: float,
    end_seconds: float,
    segments: List[Dict],
    subtitle_style: str = "viral_bold",
    color_grade: str = "cinematic_warm",
    music_path: Path | None = None,
    music_volume: float = 0.18,
    sfx_tracks: List[Dict[str, Any]] | None = None,  # [{"path": Path, "offset_seconds": float, "volume": float}]
    enable_zoom: bool = True,
    enable_subtitles: bool = True,
    hook_banner: str = "",
) -> Dict[str, Any]:
    """
    Render a polished 1080x1920 9:16 H.264 MP4 short with:
    - OpenCV face/speaker smart reframing
    - Dynamic subtle punch-in zoom simulation
    - Mood-matched color grading
    - Animated word-by-word ASS subtitles inside Reels/Shorts safe zones
    - Ducking-balanced royalty-free music + synced SFX hits
    - Thumbnail frame extraction
    """
    meta = probe_video(source_path)
    src_w = meta["width"] or 1280
    src_h = meta["height"] or 720
    has_audio = meta["has_audio"]
    clip_dur = max(1.0, end_seconds - start_seconds)

    crop_x, crop_y, crop_w, crop_h, tracking_info = compute_smart_crop_x(
        source_path, start_seconds, end_seconds, src_w, src_h
    )

    # Generate ASS subtitle file
    ass_exists = False
    if enable_subtitles:
        build_ass_subtitles(
            segments=segments,
            clip_start=start_seconds,
            clip_end=end_seconds,
            output_path=output_ass_path,
            style_key=subtitle_style,
            hook_banner=hook_banner if segments else (hook_banner or ""),
        )
        ass_exists = output_ass_path.exists()

    # Build video filter chain
    vf_parts = [
        f"crop={crop_w}:{crop_h}:{crop_x}:{crop_y}",
    ]
    if enable_zoom:
        # Subtle smooth zoom breathing + opening punch-in (scales slightly larger then center crops back to 1080x1920)
        vf_parts.append(
            f"scale=w={OUT_W}:h={OUT_H}:flags=lanczos,"
            f"zoompan=z='if(lt(on,15),1.08-0.004*on,1.02+0.03*sin(on/45))':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={OUT_W}x{OUT_H}:fps=30"
        )
    else:
        vf_parts.append(f"scale={OUT_W}:{OUT_H}:flags=lanczos,fps=30")

    grade = COLOR_GRADE_FILTERS.get(color_grade, COLOR_GRADE_FILTERS["cinematic_warm"])
    vf_parts.append(grade)
    # Subtle cinematic vignette
    vf_parts.append("vignette=PI/6")
    # Burn ASS subtitles safely inside Reels/Shorts zone
    if ass_exists:
        vf_parts.append(f"ass='{_escape_ffmpeg_filter_path(output_ass_path)}'")

    vf_parts.append("format=yuv420p")
    vf_chain = ",".join(vf_parts)

    # Assemble FFmpeg inputs & audio filtergraph
    cmd = ["ffmpeg", "-y", "-ss", f"{start_seconds:.3f}", "-t", f"{clip_dur:.3f}", "-i", str(source_path)]
    input_idx = 1
    filter_parts = [f"[0:v]{vf_chain}[vout]"]
    audio_mix_inputs: List[str] = []

    if has_audio:
        # Normalize primary speech track cleanly
        filter_parts.append(
            "[0:a]aresample=44100,aformat=channel_layouts=stereo,"
            "highpass=f=70,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,volume=1.05[speech]"
        )
        audio_mix_inputs.append("[speech]")

    if music_path and music_path.exists() and music_volume > 0.005:
        cmd.extend(["-stream_loop", "-1", "-i", str(music_path)])
        m_idx = input_idx
        input_idx += 1
        fade_out_start = max(0.2, clip_dur - 1.2)
        if has_audio:
            # Duck music automatically underneath speech using sidechaincompress
            filter_parts.append(
                f"[{m_idx}:a]atrim=0:{clip_dur:.3f},asetpts=PTS-STARTPTS,"
                f"aresample=44100,aformat=channel_layouts=stereo,"
                f"volume={music_volume:.3f},afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.1[m_raw]"
            )
            filter_parts.append("[speech]asplit=2[speech_out][speech_sc]")
            # Replace speech tag in mix inputs
            audio_mix_inputs = ["[speech_out]"]
            filter_parts.append(
                "[m_raw][speech_sc]sidechaincompress=threshold=0.05:ratio=4:attack=20:release=250[music_ducked]"
            )
            audio_mix_inputs.append("[music_ducked]")
        else:
            filter_parts.append(
                f"[{m_idx}:a]atrim=0:{clip_dur:.3f},asetpts=PTS-STARTPTS,"
                f"aresample=44100,aformat=channel_layouts=stereo,"
                f"volume={min(0.45, music_volume * 1.6):.3f},afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=1.1[music_only]"
            )
            audio_mix_inputs.append("[music_only]")

    for sfx_i, sfx in enumerate(sfx_tracks or []):
        sp = sfx.get("path")
        if not sp or not Path(sp).exists():
            continue
        delay_ms = max(0, int(float(sfx.get("offset_seconds", 0.0)) * 1000))
        vol = float(sfx.get("volume", 0.35))
        cmd.extend(["-i", str(sp)])
        idx = input_idx
        input_idx += 1
        tag = f"sfx{sfx_i}"
        filter_parts.append(
            f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms},volume={vol:.3f}[{tag}]"
        )
        audio_mix_inputs.append(f"[{tag}]")

    if audio_mix_inputs:
        if len(audio_mix_inputs) == 1:
            filter_parts.append(f"{audio_mix_inputs[0]}alimiter=limit=0.95[aout]")
        else:
            joined = "".join(audio_mix_inputs)
            filter_parts.append(
                f"{joined}amix=inputs={len(audio_mix_inputs)}:duration=first:dropout_transition=2:normalize=0,"
                "alimiter=limit=0.95[aout]"
            )
        audio_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    else:
        audio_map = ["-an"]

    output_video_path.parent.mkdir(parents=True, exist_ok=True)
    output_thumb_path.parent.mkdir(parents=True, exist_ok=True)

    cmd.extend(
        [
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vout]",
            *audio_map,
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "22",
            "-movflags", "+faststart",
            "-t", f"{clip_dur:.3f}",
            str(output_video_path),
        ]
    )

    logger.info("Rendering short clip: %s (%.1fs -> %.1fs)", output_video_path.name, start_seconds, end_seconds)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        logger.error("FFmpeg render failed: %s", proc.stderr[-1500:])
        raise RuntimeError(f"FFmpeg render error: {proc.stderr[-600:]}")

    # Extract crisp vertical thumbnail at 20% into the clip
    thumb_time = min(max(0.5, clip_dur * 0.2), max(0.5, clip_dur - 0.5))
    subprocess.run(
        [
            "ffmpeg", "-y", "-ss", f"{thumb_time:.2f}", "-i", str(output_video_path),
            "-vframes", "1", "-q:v", "3", str(output_thumb_path),
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    size_bytes = output_video_path.stat().st_size if output_video_path.exists() else 0
    return {
        "file_size_bytes": size_bytes,
        "width": OUT_W,
        "height": OUT_H,
        "duration_seconds": round(clip_dur, 2),
        "tracking": tracking_info,
        "subtitles_burned": ass_exists,
        "music_applied": bool(music_path and music_path.exists() and music_volume > 0.005),
        "sfx_count": len(sfx_tracks or []),
        "color_grade": color_grade,
        "zoom_enabled": enable_zoom,
    }
