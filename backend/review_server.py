"""Separate review-only service for use behind an authenticated HTTPS gateway."""
from fastapi import FastAPI
from app.studio import router

app = FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
for route in router.routes:
    if getattr(route, "path", "") in {"/api/review","/api/review/notes","/api/review/access","/api/review/media","/api/review/login"}:
        app.router.routes.append(route)
