from fastapi import APIRouter

from app.api.v1 import (
    ai,
    admin,
    alerts,
    analytics,
    auth,
    catalogue,
    connections,
    events,
    health,
    imports,
    stock,
    sync,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(catalogue.router)
api_router.include_router(events.router)
api_router.include_router(stock.router)
api_router.include_router(sync.router)
api_router.include_router(alerts.router)
api_router.include_router(imports.router)
api_router.include_router(connections.router)
api_router.include_router(analytics.router)
api_router.include_router(ai.router)
