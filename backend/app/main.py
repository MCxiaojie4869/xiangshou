from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import init_db
from app.routers import (
    ai,
    auth,
    batches,
    catalog,
    family,
    health_profiles,
    logs,
    medicines,
    plans,
    recognize,
)
from app.services.media_storage import UPLOADS_ROOT, ensure_upload_dirs
from app.services.scheduler import start_scheduler, stop_scheduler

ALLOWED_METHOD_OVERRIDES = {"PATCH", "PUT", "DELETE"}


class HTTPMethodOverrideMiddleware:
    """Rewrite POST requests carrying X-HTTP-Method-Override for wx.request compatibility."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") == "http" and scope.get("method") == "POST":
            for name, value in scope.get("headers", ()):
                if name.lower() == b"x-http-method-override":
                    override = value.decode("ascii", errors="ignore").strip().upper()
                    if override in ALLOWED_METHOD_OVERRIDES:
                        scope = {**scope, "method": override}
                    break
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables and APScheduler daily expiry job on startup."""
    ensure_upload_dirs()
    init_db()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


ensure_upload_dirs()

app = FastAPI(
    title="箱守（XiangShou）家庭智能药箱管理系统 API",
    description="Phase 3 后端服务：认证、家庭共享、批号效期折算、FEFO 扣减、定时预警、标准药库与 AI 防错识别",
    version="0.3.0",
    lifespan=lifespan,
)

app.add_middleware(HTTPMethodOverrideMiddleware)

raw_origins = settings.CORS_ORIGINS.strip()
if raw_origins == "*":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(auth.router)
app.include_router(family.router)
app.include_router(health_profiles.router)
app.include_router(medicines.router)
app.include_router(batches.router)
app.include_router(logs.router)
app.include_router(catalog.router)
app.include_router(recognize.router)
app.include_router(ai.router)
app.include_router(plans.router)
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_ROOT)), name="uploads")


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "service": "xiangshou-backend"}
