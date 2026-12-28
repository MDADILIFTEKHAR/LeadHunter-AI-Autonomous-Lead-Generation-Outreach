import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from backend.api.v1.router import api_v1_router
from backend.config import settings
from backend.db.models import Lead
from backend.db.session import get_db, init_db

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
templates = Jinja2Templates(directory=os.path.join(ROOT_DIR, "demo", "templates"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=f"{settings.APP_NAME} SaaS API",
        description="Autonomous B2B Lead Generation, AI Business Intelligence, Scoring, and Human-Approved Outreach Platform.",
        version="2.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Workspace-ID"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)

    @app.get("/health", tags=["System"])
    def health():
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "version": "2.0.0",
            "environment": settings.ENVIRONMENT,
            "dry_run": settings.DRY_RUN,
        }

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard():
        return FileResponse(os.path.join(ROOT_DIR, "frontend.html"))

    @app.get("/preview/{slug}", response_class=HTMLResponse, include_in_schema=False)
    def preview_page(request: Request, slug: str, db: Session = Depends(get_db)):
        lead = db.query(Lead).filter(Lead.demo_slug == slug).first()
        if not lead:
            raise HTTPException(status_code=404, detail="Demo preview not found.")
        return templates.TemplateResponse(
            "preview.html",
            {
                "request": request,
                "business_name": lead.business_name,
                "city": lead.city,
                "category": lead.category,
                "phone": lead.phone,
                "address": lead.address,
                "rating": lead.rating if lead.rating is not None else "N/A",
            },
        )

    return app


app = create_app()
