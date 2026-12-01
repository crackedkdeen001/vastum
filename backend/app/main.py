from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import install_log_filters
from app.services.ai.job import run_ai_all_facilities
from app.services.connections.sync import run_due_connections


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Africa/Lagos")
    # BE-IMP-10: database links that are due, checked every 5 minutes.
    scheduler.add_job(run_due_connections, "interval", minutes=5, id="db-links",
                      max_instances=1, coalesce=True)
    # BE-AI: forecasts and recommendations for every facility, nightly at 02:00 Lagos.
    scheduler.add_job(run_ai_all_facilities, "cron", hour=2, minute=0, id="ai-nightly",
                      max_instances=1, coalesce=True, misfire_grace_time=3600)
    return scheduler


def scheduled_jobs(settings: Settings) -> list:
    return build_scheduler().get_jobs() if settings.enable_scheduler else []


def _lifespan(settings: Settings):
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        scheduler = None
        if settings.enable_scheduler:
            scheduler = build_scheduler()
            scheduler.start()
        yield
        if scheduler:
            scheduler.shutdown(wait=False)
    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    install_log_filters()
    app = FastAPI(title="Vastum API", version="0.1.0", lifespan=_lifespan(settings))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,  # bearer tokens, no cookies
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Location"],  # BE-API-05: the frontend reads the invite id from it
    )
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
