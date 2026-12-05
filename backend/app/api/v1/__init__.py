"""All v1 routes. To add a module: create app/api/v1/<name>.py with a router and include it below."""
from fastapi import APIRouter
from . import health, auth, profile, funds

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(funds.router)
