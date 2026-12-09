"""All v1 routes. To add a module: create app/api/v1/<name>.py with a router and include it below."""
from fastapi import APIRouter
from . import health, auth, profile, funds, instruments, market, orders, portfolio, watchlists, alerts, notifications, mutual_funds, ipos

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(funds.router)
api_router.include_router(instruments.router)
api_router.include_router(market.router)
api_router.include_router(orders.router)
api_router.include_router(portfolio.router)
api_router.include_router(watchlists.router)
api_router.include_router(alerts.router)
api_router.include_router(notifications.router)
api_router.include_router(mutual_funds.router)
api_router.include_router(ipos.router)