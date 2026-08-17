import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.config import settings
from app.db.database import Base, engine
from app.api import rules_router, webhook_router, stats_router

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for database initialization on startup."""
    logger.info("Initializing database tables...")
    Base.metadata.create_all(bind=engine)
    logger.info("Database initialization complete.")
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Production-ready backend for LinkPlease Instagram automation internship assignment",
    lifespan=lifespan
)

# Register API Routers
app.include_router(rules_router)
app.include_router(webhook_router)
app.include_router(stats_router)


@app.get("/")
def read_root():
    return {
        "name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}
