"""Redis connection and job management services."""
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

import redis.asyncio as redis
from pydantic import BaseModel

from app.core import settings, logger


class JobState(BaseModel):
    """Represents the state of a report job."""
    job_id: str
    status: str  # QUEUED, RUNNING, SUCCEEDED, FAILED
    report_type: str
    params: dict
    created_at: str
    updated_at: str
    artifact_path: Optional[str] = None
    error_message: Optional[str] = None
    requested_by: str = "anonymous"


class JobPayload(BaseModel):
    """Payload sent to the job queue."""
    job_id: str
    report_type: str
    params: dict
    requested_by: str = "anonymous"
    created_at: str


class RedisService:
    """Service for Redis operations - job queue and state management."""
    
    _pool: Optional[redis.ConnectionPool] = None
    
    @classmethod
    async def get_pool(cls) -> redis.ConnectionPool:
        """Get or create Redis connection pool."""
        if cls._pool is None:
            cls._pool = redis.ConnectionPool.from_url(
                settings.redis_url,
                decode_responses=True
            )
        return cls._pool
    
    @classmethod
    async def get_client(cls) -> redis.Redis:
        """Get a Redis client from the pool."""
        pool = await cls.get_pool()
        return redis.Redis(connection_pool=pool)
    
    @classmethod
    async def close(cls) -> None:
        """Close the Redis connection pool."""
        if cls._pool:
            await cls._pool.disconnect()
            cls._pool = None


async def create_job(report_type: str, params: dict, requested_by: str = "anonymous") -> JobState:
    """Create a new report job, store state, and enqueue for processing."""
    client = await RedisService.get_client()
    
    job_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    
    # Create job state
    job_state = JobState(
        job_id=job_id,
        status="QUEUED",
        report_type=report_type,
        params=params,
        created_at=now,
        updated_at=now,
        requested_by=requested_by,
    )
    
    # Store state in Redis hash - need to serialize dict fields
    state_key = f"{settings.job_state_prefix}{job_id}"
    state_data = job_state.model_dump()
    # Redis hash values must be strings - serialize params dict
    state_data["params"] = json.dumps(state_data["params"])
    # Filter out None values as Redis can't store them
    state_data = {k: v for k, v in state_data.items() if v is not None}
    await client.hset(state_key, mapping=state_data)
    await client.expire(state_key, settings.job_ttl_seconds)
    
    # Create queue payload
    payload = JobPayload(
        job_id=job_id,
        report_type=report_type,
        params=params,
        requested_by=requested_by,
        created_at=now,
    )
    
    # Enqueue job
    await client.lpush(settings.job_queue_key, payload.model_dump_json())
    
    logger.info(
        "Job created and enqueued",
        extra={"job_id": job_id, "action": "job_created"}
    )
    
    return job_state


async def get_job_state(job_id: str) -> Optional[JobState]:
    """Get the current state of a job."""
    client = await RedisService.get_client()
    
    state_key = f"{settings.job_state_prefix}{job_id}"
    data = await client.hgetall(state_key)
    
    if not data:
        return None
    
    # Convert params from string to dict if needed
    if isinstance(data.get("params"), str):
        data["params"] = json.loads(data["params"])
    
    return JobState(**data)


async def check_redis_health() -> bool:
    """Check if Redis is healthy."""
    try:
        client = await RedisService.get_client()
        await client.ping()
        return True
    except Exception:
        return False
