from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1 import api_router
from app.core.config import settings
from app.core.errors import register_error_handlers


@asynccontextmanager
async def lifespan(_):
    scheduler = None
    if settings.SCHEDULER_ENABLED:
        from app.jobs.scheduler import start_scheduler
        scheduler = start_scheduler()
    yield
    if scheduler: scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION,lifespan=lifespan,
                  description="Paper-trading platform for Indian markets. Demo only: virtual money, no real trading.")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
