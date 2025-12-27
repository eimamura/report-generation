"""FastAPI main application."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import reports_router, health_router
from app.ws import ws_router, redis_listener
from app.services import RedisService
from app.core import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting application...")
    
    # Start Redis pub/sub listener in background
    listener_task = asyncio.create_task(redis_listener())
    
    yield
    
    # Shutdown
    logger.info("Shutting down application...")
    listener_task.cancel()
    try:
        await listener_task
    except asyncio.CancelledError:
        pass
    await RedisService.close()


app = FastAPI(
    title="PDF Report Generation API",
    description="Asynchronous PDF report generation with real-time notifications",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health_router, prefix="/api")
app.include_router(reports_router, prefix="/api")
app.include_router(ws_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "PDF Report Generation API",
        "version": "0.1.0",
        "docs": "/docs",
    }
