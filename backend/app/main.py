from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api import assets, auth, channels, clips, dashboard, jobs, social
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import decode_access_token
from app.core.ws_manager import ws_manager
from app.services.audio_library import ensure_audio_library
from app.services.job_queue import start_background_workers, stop_background_workers

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure schema exists & royalty-free audio/SFX library is synthesized
    Base.metadata.create_all(bind=engine)
    ws_manager.set_loop(asyncio.get_running_loop())
    db = SessionLocal()
    try:
        ensure_audio_library(db)
    finally:
        db.close()

    start_background_workers()
    logger.info("AutoClipper AI API ready (worker_mode=%s, ai_provider=%s)", settings.worker_mode, settings.ai_provider)
    yield
    stop_background_workers()


app = FastAPI(
    title="AutoClipper AI API",
    version="1.0.0",
    description="Autonomous AI short-form video clipping, editing, subtitle, audio/SFX, approval, and publishing platform.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(channels.router)
app.include_router(jobs.router)
app.include_router(clips.router)
app.include_router(social.router)
app.include_router(dashboard.router)
app.include_router(assets.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": settings.app_name,
        "ai_provider": settings.ai_provider,
        "worker_mode": settings.worker_mode,
        "youtube_oauth_configured": settings.youtube_oauth_configured,
        "instagram_oauth_configured": settings.instagram_oauth_configured,
    }


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket, token: str = Query(default="")):
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        await websocket.close(code=4401)
        return
    user_id = payload["sub"]
    await ws_manager.connect(user_id, websocket)
    try:
        await websocket.send_json({"type": "connected", "data": {"user_id": user_id}})
        while True:
            # Keep connection alive; ignore client pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(user_id, websocket)
    except Exception:
        ws_manager.disconnect(user_id, websocket)
