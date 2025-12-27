"""Health check endpoint."""
from fastapi import APIRouter

from app.services import check_redis_health

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict:
    """
    Health check endpoint.
    
    Returns service health status including Redis connectivity.
    """
    redis_ok = await check_redis_health()
    
    status = "healthy" if redis_ok else "unhealthy"
    
    return {
        "status": status,
        "redis": "connected" if redis_ok else "disconnected",
    }
