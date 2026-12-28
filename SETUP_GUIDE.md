# Setup Guide & Required API Credentials

AutoClipper AI works out of the box locally for authorized video uploads, FFmpeg/OpenCV 9:16 editing, animated subtitles, royalty-free audio/SFX mixing, approval workflow, and analytics. Add the environment variables below in `.env` to unlock live AI semantic analysis, Whisper transcription, YouTube monitoring via API, and OAuth publishing.

## 1. Core Security Secrets (Required for Production)

```env
SECRET_KEY=<generate a 64-char random hex string>
TOKEN_ENCRYPTION_KEY=<generate Fernet key>
```

Generate a Fernet key:
```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## 2. AI Analysis & Transcription (Recommended)

### Option A — Google Gemini API
- Get an API key from Google AI Studio.
- Enables semantic viral hook detection, Hindi/Hinglish/English audio transcription, and non-clickbait viral metadata generation.
```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash
```

### Option B — OpenAI API (GPT + Whisper)
- Enables GPT clip scoring/metadata and word-level Whisper-1 timestamps.
```env
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-4o-mini
```

### Option C — Local Faster-Whisper (Self-Hosted STT)
```bash
pip install faster-whisper
```
```env
WHISPER_ENABLED=true
WHISPER_MODEL=small   # base | small | medium | large-v3
```

## 3. YouTube Data API v3 & Google OAuth 2.0 (Shorts Publishing)

1. Open Google Cloud Console → Create/select a project.
2. Enable **YouTube Data API v3**.
3. Create an **API Key** (optional, improves channel URL resolution & monitoring) → set `YOUTUBE_API_KEY`.
4. Configure **OAuth Consent Screen** and add scopes:
   - `https://www.googleapis.com/auth/youtube.upload`
   - `https://www.googleapis.com/auth/youtube.readonly`
5. Create an **OAuth 2.0 Client ID (Web application)** with Authorized Redirect URI:
   - Local: `http://localhost:8000/api/social/youtube/callback`
   - Production: `https://api.yourdomain.com/api/social/youtube/callback`
6. Add to `.env`:
```env
YOUTUBE_API_KEY=your_youtube_data_api_key
GOOGLE_CLIENT_ID=your_client_id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your_client_secret
GOOGLE_REDIRECT_URI=http://localhost:8000/api/social/youtube/callback
```

## 4. Meta / Instagram Graph API OAuth 2.0 (Reels Publishing)

1. Ensure your Instagram account is a **Business** or **Creator** account linked to a **Facebook Page**.
2. Create an app in Meta for Developers → Add **Instagram Graph API** / **Facebook Login for Business**.
3. Configure Valid OAuth Redirect URI:
   - Local: `http://localhost:8000/api/social/instagram/callback`
   - Production: `https://api.yourdomain.com/api/social/instagram/callback`
4. Request permissions:
   - `instagram_basic`
   - `instagram_content_publish`
   - `pages_show_list`
   - `pages_read_engagement`
5. **Public HTTPS Media URL Requirement**: Meta's servers must download the rendered MP4 from a public `https://` URL. Configure S3/R2/MinIO below:
```env
META_APP_ID=your_meta_app_id
META_APP_SECRET=your_meta_app_secret
META_REDIRECT_URI=http://localhost:8000/api/social/instagram/callback
META_GRAPH_VERSION=v21.0

S3_BUCKET=your-bucket-name
S3_ENDPOINT_URL=https://your-r2-or-s3-endpoint
S3_ACCESS_KEY_ID=your_access_key
S3_SECRET_ACCESS_KEY=your_secret_key
S3_REGION=auto
```

## 5. Production Database & Queue

In `docker-compose.yml`, the app automatically switches to:
- `DATABASE_URL=postgresql+psycopg://...`
- `REDIS_URL=redis://redis:6379/0`
- `WORKER_MODE=celery`
- Runs `alembic upgrade head` automatically on startup.
