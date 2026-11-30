from contextlib import asynccontextmanager
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import install_log_filters
from app.services.connections.sync import run_due_connections
from app.services.email.dispatch import run_outbox_worker


def _lifespan(settings: Settings):
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        scheduler = None
        if settings.enable_scheduler:
            scheduler = AsyncIOScheduler(timezone="Africa/Lagos")
            # BE-MAIL-01/06: every 30 s, and once straight away on startup.
            scheduler.add_job(run_outbox_worker, "interval", seconds=30, id="email-outbox",
                              max_instances=1, coalesce=True,
                              next_run_time=datetime.now())
            # BE-IMP-10: database links that are due, checked every 5 minutes.
            scheduler.add_job(run_due_connections, "interval", minutes=5, id="db-links",
                              max_instances=1, coalesce=True)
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
