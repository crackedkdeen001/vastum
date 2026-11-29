from fastapi import APIRouter

from app.api.v1 import auth, catalogue, events, health, stock

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(catalogue.router)
api_router.include_router(events.router)
api_router.include_router(stock.router)
