"""Isolated local UI test server. No publishing routes, workers or external accounts."""
import os
from pathlib import Path
os.environ.update(STORAGE_DIR=str(Path(__file__).parent.resolve() / "storage/studio-check"),
                  DISABLE_PUBLISHING="true", GROQ_API_KEY="", GEMINI_API_KEY="", PEXELS_API_KEY="",
                  HF_HUB_OFFLINE="1")
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.main import app as studio
from app.studio import router

app = FastAPI(title="Offline ClipStudio preview")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:37732","http://localhost:37732"],
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
from app.pipeline.broll_catalog import router as catalog_router
app.include_router(catalog_router)
from app.pipeline.visual_search import router as visual_router
app.include_router(visual_router)
for route in studio.routes:
    path = getattr(route, "path", "")
    if path.startswith(("/api/jobs", "/api/clips/", "/api/broll/", "/api/sound/")) or path in (
            "/api/upload-video","/api/source-quality","/api/upload-thumbnail","/api/music-presets","/api/providers","/api/upload-music",
            "/api/captions/hinglish-polish","/api/title-preview"):
        app.router.routes.append(route)
