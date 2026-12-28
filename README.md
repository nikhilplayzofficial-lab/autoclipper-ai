# AutoClipper AI — Autonomous Short-Form Video Platform

A self-hosted, production-oriented SaaS platform that monitors selected YouTube channels, analyzes authorized source videos for viral moments, automatically edits 9:16 vertical shorts (`1080×1920`, H.264 MP4) with active speaker face-tracking, animated word-by-word subtitles, mood-matched royalty-free music & SFX, and presents finished clips in a dark premium Approval Center for explicit one-click publishing to YouTube Shorts and Instagram Reels.

## Architecture

- **Frontend (`frontend/`)**: Next.js (App Router), TypeScript, Tailwind CSS, Framer Motion, Lucide Icons, Recharts.
- **Backend (`backend/`)**: FastAPI, SQLAlchemy 2.0, Alembic migrations, JWT + bcrypt auth, Fernet-encrypted OAuth tokens, WebSockets (`/ws/live`).
- **Database**: PostgreSQL 16 (production / Docker Compose) or zero-config SQLite WAL (local instant run).
- **Background Jobs**: Persistent DB-backed job queue with automatic retries & restart recovery (`WORKER_MODE=inprocess`), plus production **Celery + Redis + Beat** (`WORKER_MODE=celery` in `docker-compose.yml`).
- **Video Processing**: FFmpeg 6+ (`libx264`, `libass` animated ASS subtitle burning, `sidechaincompress` audio ducking, color grading, zoompan) + OpenCV Haar face/speaker tracking & scene/motion analysis.
- **Audio Library**: Built-in procedurally synthesized royalty-free CC0 WAV music beds (6 moods) & SFX (5 effects) stored in `storage/audio_library/`.
- **AI & Transcription**: Modular engines — supports **Gemini API**, **OpenAI API (GPT + Whisper)**, optional local **faster-whisper**, plus a zero-key **Local Signal + OpenCV Analyzer** that scores real audio energy, cuts, motion, and face framing.

## Quick Start (Local Development)

### 1. Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
On first boot, the backend automatically initializes the schema, synthesizes all 11 royalty-free WAV audio/SFX files, and starts the persistent background job worker and channel monitoring scheduler.

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`, create your workspace account, and start adding channels or uploading authorized videos.

## Production Deployment (Docker Compose)

```bash
cp .env.example .env
# Fill in SECRET_KEY, TOKEN_ENCRYPTION_KEY, and optional API/OAuth keys in .env
docker compose up -d --build
```
This launches:
- `postgres` (PostgreSQL 16)
- `redis` (Redis 7)
- `backend` (FastAPI + Alembic migrations)
- `worker` (Celery worker for concurrent video processing)
- `beat` (Celery Beat periodic YouTube channel monitor)
- `frontend` (Next.js production build)

See [SETUP_GUIDE.md](./SETUP_GUIDE.md) for required API keys, OAuth redirect URIs, S3 storage configuration, and platform compliance details.

## Implemented Features

1. **Authentication & Per-User Isolation**: Email/password registration & login (bcrypt + JWT), editable pipeline preferences.
2. **YouTube Channel Monitoring**: Resolves `@handle`, `/channel/UC...`, or direct `UC...` IDs using YouTube Data API v3 or public metadata + official Atom RSS feeds. Scheduled background polling with idempotency.
3. **Authorized Video Ingestion**: Direct MP4/MOV/MKV/WEBM upload or non-DRM direct media URL import with SHA-256 deduplication and optional plain-text/SRT transcript input.
4. **AI Viral Moment Detection & 6-Metric Scoring**:
   - Hook strength (25%), Engagement potential (20%), Emotional impact (15%), Storytelling quality (15%), Retention potential (15%), Audio & visual quality (10%).
   - Uses Gemini or OpenAI when API keys are set, otherwise real acoustic RMS energy + OpenCV motion/scene-cut/face analyzer. Overlap deduplication via IoU suppression.
5. **Automated 9:16 Video Editing**:
   - OpenCV active speaker / face tracking crop to `1080×1920` (H.264, `yuv420p`, AAC 192kbps, `+faststart`).
   - Subtle dynamic punch-in zoom, mood-specific color grading, vignette, automatic sidechain audio ducking under speech, synced SFX hits, and JPEG thumbnail generation.
6. **Animated Subtitle Engine**:
   - Word-by-word animated ASS karaoke/emphasis captions inside platform-safe areas (`margin_v >= 330px`).
   - 5 styles (`Viral Bold`, `Aura Emerald`, `Minimal Clean`, `Comedy Pop`, `Cinematic Gold`) supporting English, Hindi, and Hinglish.
7. **Viral Metadata Generator**: Generates headline, YouTube Shorts title, Instagram caption, description, hashtags, and category (LLM or grounded local generator).
8. **Approval Center & Re-Edit Workflow**: Real playable 9:16 preview, score breakdown, editable metadata, platform selector (`Instagram`, `YouTube`, `Both`), and strictly `APPROVE & PUBLISH`, `REJECT`, and `RE-EDIT` (re-renders via FFmpeg).
9. **Social Media OAuth Integrations**: Real Google OAuth 2.0 (YouTube Shorts resumable upload + token refresh) & Meta Graph API OAuth 2.0 (Instagram Business/Creator Reels publishing). Tokens encrypted with Fernet at rest.
10. **Live Dashboard, Processing Queue & Analytics**: Real-time WebSocket updates, retryable jobs with logs, notifications, and DB-computed Recharts analytics.

## Known Limitations & Compliance Notes

- **Copyright & DRM Compliance**: Direct YouTube video stream downloading (`youtube.com/watch`, `youtu.be/`) is intentionally disabled to respect platform Terms of Service and DRM. Channels are monitored via official feeds/API; users attach or upload authorized source media (owned/licensed MP4s or direct non-DRM URLs).
- **Instagram Reels Publishing**: Meta's Graph API requires `video_url` to be publicly reachable via `https://`. Configure S3-compatible object storage (`S3_BUCKET`, `S3_ENDPOINT_URL`, etc.) or expose `PUBLIC_BASE_URL` over HTTPS for live Reels publishing.
- **Speech-to-Text Without API Keys**: Without `OPENAI_API_KEY`, `GEMINI_API_KEY`, or enabling local `faster-whisper`, the system uses acoustic energy/vision scoring and does not fabricate speech transcripts (you can still paste plain text or SRT during upload).
- **OAuth App Verification**: Production YouTube uploads and Instagram Reels publishing require approved Google/Meta developer app credentials and scopes. Unconfigured platforms honestly report `not_configured` / `blocked_no_account` instead of simulating publishing.
