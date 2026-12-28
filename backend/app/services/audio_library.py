from __future__ import annotations

import logging
import wave
from pathlib import Path
from typing import Dict, List

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.schema import AudioAsset

logger = logging.getLogger(__name__)

SAMPLE_RATE = 44100


def _write_wav_stereo(path: Path, left: np.ndarray, right: np.ndarray | None = None) -> None:
    if right is None:
        right = left
    left = np.clip(left, -0.95, 0.95)
    right = np.clip(right, -0.95, 0.95)
    stereo = np.column_stack((left, right))
    pcm = (stereo * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())


def _lowpass(sig: np.ndarray, alpha: float = 0.08) -> np.ndarray:
    """Simple fast vectorized-friendly exponential moving average lowpass filter."""
    out = np.empty_like(sig)
    prev = 0.0
    for i in range(0, len(sig), 256):
        chunk = sig[i : i + 256]
        for j in range(len(chunk)):
            prev = prev + alpha * (chunk[j] - prev)
            out[i + j] = prev
    return out


def _synth_aura_bed(duration: float = 32.0) -> np.ndarray:
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    # Deep dark minor bass progression (C2 -> Ab1 -> F1 -> G1)
    bar_len = 4.0
    notes = [65.41, 51.91, 43.65, 49.00]
    bar_idx = ((t // bar_len).astype(int)) % len(notes)
    freq = np.array([notes[i] for i in bar_idx])
    phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    sub = 0.45 * np.sin(phase) + 0.18 * np.sin(2 * phase)
    # Rhythmic sidechain pump at 105 BPM
    beat = (t * (105.0 / 60.0)) % 1.0
    pump = 0.35 + 0.65 * (1.0 - np.exp(-beat * 5.0))
    # Subtle kick pulse every 2 beats
    k_phase = (t * (105.0 / 120.0)) % 1.0
    kick = 0.32 * np.sin(2 * np.pi * (55 * np.exp(-k_phase * 14) + 36) * k_phase) * np.exp(-k_phase * 10)
    # Atmospheric fifth shimmer
    shimmer = 0.08 * np.sin(2 * np.pi * (freq * 3.0) * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t))
    sig = (sub * pump + kick + shimmer) * 0.65
    # Fade edges smoothly
    fade = int(SAMPLE_RATE * 1.2)
    sig[:fade] *= np.linspace(0, 1, fade)
    sig[-fade:] *= np.linspace(1, 0, fade)
    return sig


def _synth_motivational_bed(duration: float = 32.0) -> np.ndarray:
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    # Uplifting pad progression (A minor -> F -> C -> G)
    chords = [
        [220.0, 261.63, 329.63],
        [174.61, 220.0, 261.63],
        [130.81, 196.0, 261.63],
        [196.0, 246.94, 293.66],
    ]
    bar = 4.0
    sig = np.zeros_like(t)
    for b_idx in range(int(duration // bar)):
        s = int(b_idx * bar * SAMPLE_RATE)
        e = min(len(t), int((b_idx + 1) * bar * SAMPLE_RATE))
        bt = t[s:e] - t[s]
        env = np.sin(np.pi * np.clip(bt / bar, 0, 1)) ** 0.45
        chord = chords[b_idx % len(chords)]
        layer = sum(np.sin(2 * np.pi * f * bt) + 0.25 * np.sin(2 * np.pi * (f * 2) * bt) for f in chord) / 3.5
        bass = 0.35 * np.sin(2 * np.pi * (chord[0] * 0.5) * bt)
        sig[s:e] += (layer * 0.45 + bass) * env
    # Subtle pulse arp
    step = (t * 4.0) % 1.0
    arp_env = np.exp(-step * 8.0)
    arp = 0.10 * np.sin(2 * np.pi * 440.0 * t) * arp_env
    sig = (sig + arp) * 0.65
    fade = int(SAMPLE_RATE * 1.2)
    sig[:fade] *= np.linspace(0, 1, fade)
    sig[-fade:] *= np.linspace(1, 0, fade)
    return sig


def _synth_funny_bed(duration: float = 28.0) -> np.ndarray:
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    bpm = 122.0
    beat_len = 60.0 / bpm
    melody = [261.63, 329.63, 392.00, 329.63, 293.66, 349.23, 392.00, 440.00]
    sig = np.zeros_like(t)
    total_beats = int(duration / beat_len)
    for i in range(total_beats):
        s = int(i * beat_len * SAMPLE_RATE)
        e = min(len(t), int((i + 0.72) * beat_len * SAMPLE_RATE))
        if e <= s:
            continue
        bt = np.linspace(0, (e - s) / SAMPLE_RATE, e - s, endpoint=False)
        f = melody[i % len(melody)]
        # Pizzicato-like bounce
        pluck = (np.sin(2 * np.pi * f * bt) + 0.4 * np.sin(2 * np.pi * (2 * f) * bt)) * np.exp(-bt * 12.0)
        bass_f = 130.81 if (i // 4) % 2 == 0 else 146.83
        bass = 0.35 * np.sin(2 * np.pi * bass_f * bt) * np.exp(-bt * 8.0) if i % 2 == 0 else 0.0
        sig[s:e] += 0.35 * pluck + bass
    sig *= 0.65
    fade = int(SAMPLE_RATE * 0.6)
    sig[:fade] *= np.linspace(0, 1, fade)
    sig[-fade:] *= np.linspace(1, 0, fade)
    return sig


def _synth_emotional_bed(duration: float = 32.0) -> np.ndarray:
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    chords = [
        [261.63, 329.63, 392.00, 493.88],  # Cmaj7
        [220.00, 261.63, 329.63, 392.00],  # Am7
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        [196.00, 246.94, 293.66, 392.00],  # G6
    ]
    bar = 4.0
    sig = np.zeros_like(t)
    for b_idx in range(int(duration // bar)):
        s = int(b_idx * bar * SAMPLE_RATE)
        e = min(len(t), int((b_idx + 1) * bar * SAMPLE_RATE))
        bt = t[s:e] - t[s]
        env = np.minimum(1.0, bt / 0.5) * np.exp(-bt * 0.32)
        chord = chords[b_idx % len(chords)]
        layer = sum(np.sin(2 * np.pi * f * bt) + 0.12 * np.sin(2 * np.pi * 2 * f * bt) for f in chord) / len(chord)
        sig[s:e] += layer * env * 0.55
    # Gentle breathing modulation
    sig *= 0.75 + 0.12 * np.sin(2 * np.pi * 0.18 * t)
    fade = int(SAMPLE_RATE * 1.5)
    sig[:fade] *= np.linspace(0, 1, fade)
    sig[-fade:] *= np.linspace(1, 0, fade)
    return sig


def _synth_storytelling_bed(duration: float = 32.0) -> np.ndarray:
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    rng = np.random.default_rng(42)
    # Warm lo-fi chords + subtle brush rhythm
    chords = [[196.0, 246.94, 293.66], [164.81, 196.0, 246.94], [146.83, 196.0, 220.0], [174.61, 220.0, 261.63]]
    bar = 4.0
    sig = np.zeros_like(t)
    for b_idx in range(int(duration // bar)):
        s = int(b_idx * bar * SAMPLE_RATE)
        e = min(len(t), int((b_idx + 1) * bar * SAMPLE_RATE))
        bt = t[s:e] - t[s]
        env = np.sin(np.pi * np.clip(bt / bar, 0, 1)) ** 0.35
        layer = sum(np.sin(2 * np.pi * f * bt) for f in chords[b_idx % len(chords)]) / 3.2
        sig[s:e] += layer * env * 0.42
    # Very gentle vinyl warmth
    hiss = rng.normal(0, 0.008, len(t))
    sig += hiss
    fade = int(SAMPLE_RATE * 1.2)
    sig[:fade] *= np.linspace(0, 1, fade)
    sig[-fade:] *= np.linspace(1, 0, fade)
    return sig


def _synth_energetic_bed(duration: float = 28.0) -> np.ndarray:
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    bpm = 126.0
    beat = (t * (bpm / 60.0)) % 1.0
    kick = 0.42 * np.sin(2 * np.pi * (80 * np.exp(-beat * 15) + 42) * beat) * np.exp(-beat * 9.0)
    hat_rng = np.random.default_rng(7)
    offbeat = ((t * (bpm / 60.0)) + 0.5) % 1.0
    hat = 0.12 * hat_rng.normal(0, 1, len(t)) * np.exp(-offbeat * 28.0)
    notes = [110.0, 110.0, 130.81, 146.83]
    idx = ((t // 1.0).astype(int)) % len(notes)
    freq = np.array([notes[i] for i in idx])
    bass = 0.25 * np.tanh(2.0 * np.sin(2 * np.pi * freq * t)) * (0.4 + 0.6 * np.exp(-beat * 4.0))
    sig = (kick + hat + bass) * 0.62
    fade = int(SAMPLE_RATE * 0.8)
    sig[:fade] *= np.linspace(0, 1, fade)
    sig[-fade:] *= np.linspace(1, 0, fade)
    return sig


def _synth_sfx_bass_hit() -> np.ndarray:
    dur = 1.4
    t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    freq = 115.0 * np.exp(-t * 4.5) + 34.0
    phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    sub = np.sin(phase) * np.exp(-t * 2.4)
    punch = 0.35 * np.tanh(3.0 * sub)
    rng = np.random.default_rng(11)
    transient = 0.18 * rng.normal(0, 1, len(t)) * np.exp(-t * 40.0)
    return np.clip((sub * 0.72 + punch * 0.3 + transient), -0.95, 0.95)


def _synth_sfx_whoosh() -> np.ndarray:
    dur = 0.85
    t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    rng = np.random.default_rng(19)
    noise = rng.normal(0, 1, len(t))
    env = np.sin(np.pi * (t / dur)) ** 1.6
    # Modulate sweep with sine resonance
    sweep = np.sin(2 * np.pi * (180 + 900 * (t / dur) ** 1.5) * t)
    sig = (_lowpass(noise, 0.15) * 0.65 + sweep * 0.15) * env
    return np.clip(sig * 0.85, -0.95, 0.95)


def _synth_sfx_riser() -> np.ndarray:
    dur = 1.8
    t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    freq = 120.0 * (10.0 ** (t / dur))
    phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    tone = np.sin(phase) * 0.35
    rng = np.random.default_rng(23)
    air = _lowpass(rng.normal(0, 1, len(t)), 0.18) * 0.25
    env = (t / dur) ** 2.0
    fade_end = int(SAMPLE_RATE * 0.04)
    env[-fade_end:] *= np.linspace(1, 0, fade_end)
    return np.clip((tone + air) * env * 0.9, -0.95, 0.95)


def _synth_sfx_pop() -> np.ndarray:
    dur = 0.22
    t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    freq = 280.0 + 480.0 * np.exp(-t * 25.0)
    sig = np.sin(2 * np.pi * np.cumsum(freq) / SAMPLE_RATE) * np.exp(-t * 22.0)
    return np.clip(sig * 0.8, -0.95, 0.95)


def _synth_sfx_ding() -> np.ndarray:
    dur = 0.9
    t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
    sig = (
        0.55 * np.sin(2 * np.pi * 1046.5 * t) * np.exp(-t * 5.0)
        + 0.30 * np.sin(2 * np.pi * 1567.98 * t) * np.exp(-t * 6.5)
        + 0.15 * np.sin(2 * np.pi * 2093.0 * t) * np.exp(-t * 9.0)
    )
    return np.clip(sig * 0.75, -0.95, 0.95)


CATALOG_SPECS: List[Dict] = [
    {
        "slug": "aura_dark_pulse",
        "name": "Dark Aura Pulse",
        "asset_type": "music",
        "mood": "aura",
        "bpm": 105,
        "duration": 32.0,
        "description": "Deep minor sub bass and cinematic shimmer tailored for confident, alpha, and aura moments.",
        "builder": _synth_aura_bed,
    },
    {
        "slug": "motivational_rise",
        "name": "Horizon Rise",
        "asset_type": "music",
        "mood": "motivational",
        "bpm": 100,
        "duration": 32.0,
        "description": "Uplifting chord swells and gentle pulse for inspiring speeches and breakthroughs.",
        "builder": _synth_motivational_bed,
    },
    {
        "slug": "funny_bouncy_pluck",
        "name": "Playful Bounce",
        "asset_type": "music",
        "mood": "funny",
        "bpm": 122,
        "duration": 28.0,
        "description": "Light pizzicato-style bounce for comedy timing, reactions, and witty punchlines.",
        "builder": _synth_funny_bed,
    },
    {
        "slug": "emotional_warm_pad",
        "name": "Golden Memory Pad",
        "asset_type": "music",
        "mood": "emotional",
        "bpm": 76,
        "duration": 32.0,
        "description": "Warm Cmaj7 instrumental pad for heartfelt stories and reflective moments.",
        "builder": _synth_emotional_bed,
    },
    {
        "slug": "storytelling_lofi",
        "name": "Midnight Story Lo-Fi",
        "asset_type": "music",
        "mood": "storytelling",
        "bpm": 84,
        "duration": 32.0,
        "description": "Subtle warm chords with vinyl texture that keep voice crystal clear during narratives.",
        "builder": _synth_storytelling_bed,
    },
    {
        "slug": "energetic_drive",
        "name": "Momentum Drive",
        "asset_type": "music",
        "mood": "energetic",
        "bpm": 126,
        "duration": 28.0,
        "description": "Crisp upbeat rhythmic pulse for high-energy discussions and fast-paced hooks.",
        "builder": _synth_energetic_bed,
    },
    {
        "slug": "sfx_bass_hit",
        "name": "Impact Bass Drop",
        "asset_type": "sfx",
        "mood": "aura",
        "bpm": 0,
        "duration": 1.4,
        "description": "Punchy cinematic sub-bass hit synced with powerful statements and hook transitions.",
        "builder": _synth_sfx_bass_hit,
    },
    {
        "slug": "sfx_whoosh",
        "name": "Cinematic Whoosh",
        "asset_type": "sfx",
        "mood": "neutral",
        "bpm": 0,
        "duration": 0.85,
        "description": "Smooth airy transition whoosh for punch-in zooms and scene shifts.",
        "builder": _synth_sfx_whoosh,
    },
    {
        "slug": "sfx_riser",
        "name": "Tension Riser",
        "asset_type": "sfx",
        "mood": "motivational",
        "bpm": 0,
        "duration": 1.8,
        "description": "Subtle upward sweep building anticipation right before a key reveal.",
        "builder": _synth_sfx_riser,
    },
    {
        "slug": "sfx_pop",
        "name": "Reaction Pop",
        "asset_type": "sfx",
        "mood": "funny",
        "bpm": 0,
        "duration": 0.22,
        "description": "Crisp comedic pop accent for funny reactions and rapid emphasis.",
        "builder": _synth_sfx_pop,
    },
    {
        "slug": "sfx_ding",
        "name": "Insight Chime",
        "asset_type": "sfx",
        "mood": "interesting_fact",
        "bpm": 0,
        "duration": 0.9,
        "description": "Clean harmonic chime for surprising facts, stats, and memorable takeaways.",
        "builder": _synth_sfx_ding,
    },
]

CATEGORY_TO_MUSIC = {
    "aura": "aura_dark_pulse",
    "motivational": "motivational_rise",
    "funny": "funny_bouncy_pluck",
    "emotional": "emotional_warm_pad",
    "storytelling": "storytelling_lofi",
    "interesting_fact": "storytelling_lofi",
    "energetic": "energetic_drive",
}

CATEGORY_TO_SFX = {
    "aura": ["sfx_whoosh", "sfx_bass_hit"],
    "motivational": ["sfx_riser", "sfx_bass_hit"],
    "funny": ["sfx_pop", "sfx_whoosh"],
    "emotional": ["sfx_whoosh"],
    "storytelling": ["sfx_whoosh"],
    "interesting_fact": ["sfx_ding", "sfx_whoosh"],
    "energetic": ["sfx_whoosh", "sfx_bass_hit"],
}


def ensure_audio_library(db: Session) -> None:
    lib_dir = settings.storage_path / "audio_library"
    lib_dir.mkdir(parents=True, exist_ok=True)

    for spec in CATALOG_SPECS:
        file_path = lib_dir / f"{spec['slug']}.wav"
        if not file_path.exists():
            logger.info("Synthesizing royalty-free audio asset: %s", spec["slug"])
            mono = spec["builder"]()
            # Subtle stereo width on music beds
            if spec["asset_type"] == "music":
                shift = int(SAMPLE_RATE * 0.012)
                right = np.roll(mono, shift)
                right[:shift] = mono[:shift]
                _write_wav_stereo(file_path, mono, right)
            else:
                _write_wav_stereo(file_path, mono, mono)

        existing = db.query(AudioAsset).filter(AudioAsset.slug == spec["slug"]).first()
        if not existing:
            asset = AudioAsset(
                slug=spec["slug"],
                name=spec["name"],
                asset_type=spec["asset_type"],
                mood=spec["mood"],
                file_path=str(file_path),
                duration_seconds=spec["duration"],
                bpm=spec["bpm"],
                description=spec["description"],
                license_info="Built-in procedurally synthesized royalty-free audio (CC0)",
            )
            db.add(asset)
        else:
            existing.file_path = str(file_path)
    db.commit()


def get_asset_path(db: Session, slug: str) -> Path | None:
    asset = db.query(AudioAsset).filter(AudioAsset.slug == slug).first()
    if asset and Path(asset.file_path).exists():
        return Path(asset.file_path)
    fallback = settings.storage_path / "audio_library" / f"{slug}.wav"
    return fallback if fallback.exists() else None
