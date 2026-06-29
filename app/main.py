from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import media_service, router
from app.core.config import settings
from app.core.logging import logger
from app.models.database import close_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("StreamDesk starting on %s:%d", settings.host, settings.port)
    yield
    logger.info("StreamDesk shutting down")
    await media_service.close()
    await close_db()


app = FastAPI(
    title="StreamDesk",
    description="AI-powered TV media controller",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount(
    "/static",
    StaticFiles(directory=str(settings.base_dir / "app" / "static")),
    name="static",
)

# Serve downloaded media files
media_dir = settings.base_dir / "media"
media_dir.mkdir(exist_ok=True)
app.mount(
    "/media",
    StaticFiles(directory=str(media_dir)),
    name="media",
)

app.include_router(router)
