"""Worker consumer - processes jobs from Redis queue."""
import json
import os
import time
import traceback
from datetime import datetime, timezone
from typing import Optional

import redis

from app.logging import logger
from app.renderer import render_pdf
from app.storage import get_storage


# Configuration from environment
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")
PDF_STORAGE_PATH = os.environ.get("PDF_STORAGE_PATH", "/data/pdfs")

# Redis keys
JOB_QUEUE_KEY = "report:queue"
JOB_STATE_PREFIX = "report:job:"
EVENTS_CHANNEL = "report:events"

# Retry configuration
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 2  # Base seconds for exponential backoff


def get_redis_client() -> redis.Redis:
    """Get a Redis client."""
    return redis.from_url(REDIS_URL, decode_responses=True)


def update_job_state(
    client: redis.Redis,
    job_id: str,
    status: str,
    artifact_path: Optional[str] = None,
    error_message: Optional[str] = None,
) -> None:
    """Update job state in Redis."""
    state_key = f"{JOB_STATE_PREFIX}{job_id}"
    now = datetime.now(timezone.utc).isoformat()
    
    updates = {
        "status": status,
        "updated_at": now,
    }
    
    if artifact_path:
        updates["artifact_path"] = artifact_path
    
    if error_message:
        updates["error_message"] = error_message
    
    client.hset(state_key, mapping=updates)
    
    logger.info(
        f"Job state updated: {status}",
        extra={"job_id": job_id, "action": "state_updated"}
    )


def publish_completion_event(
    client: redis.Redis,
    job_id: str,
    status: str,
    error_message: Optional[str] = None,
) -> None:
    """Publish job completion event to Redis pub/sub."""
    event = {
        "type": "report.done",
        "job_id": job_id,
        "status": status,
        "download_url": f"/api/reports/{job_id}/download" if status == "SUCCEEDED" else None,
        "error_message": error_message,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    
    client.publish(EVENTS_CHANNEL, json.dumps(event))
    
    logger.info(
        f"Published completion event: {status}",
        extra={"job_id": job_id, "action": "event_published"}
    )


def process_job(client: redis.Redis, job_data: dict) -> None:
    """Process a single job."""
    job_id = job_data["job_id"]
    report_type = job_data["report_type"]
    params = job_data.get("params", {})
    
    start_time = time.time()
    
    try:
        # Update state to RUNNING
        update_job_state(client, job_id, "RUNNING")
        
        logger.info(
            f"Processing job: {report_type}",
            extra={"job_id": job_id, "action": "job_started"}
        )
        
        # Render PDF
        storage = get_storage()
        pdf_path = render_pdf(
            job_id=job_id,
            report_type=report_type,
            params=params,
            output_path=PDF_STORAGE_PATH,
        )
        
        # Calculate duration
        duration_ms = int((time.time() - start_time) * 1000)
        
        # Update state to SUCCEEDED
        update_job_state(client, job_id, "SUCCEEDED", artifact_path=pdf_path)
        
        # Publish completion event
        publish_completion_event(client, job_id, "SUCCEEDED")
        
        logger.info(
            f"Job completed successfully",
            extra={"job_id": job_id, "action": "job_finished", "duration_ms": duration_ms}
        )
        
    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        error_message = str(e)
        
        logger.error(
            f"Job failed: {error_message}",
            extra={"job_id": job_id, "action": "job_failed", "duration_ms": duration_ms}
        )
        logger.error(traceback.format_exc())
        
        # Update state to FAILED
        update_job_state(client, job_id, "FAILED", error_message=error_message)
        
        # Publish completion event
        publish_completion_event(client, job_id, "FAILED", error_message=error_message)


def consumer_loop() -> None:
    """Main consumer loop - continuously processes jobs from the queue."""
    logger.info("Worker starting...")
    
    client = get_redis_client()
    
    # Wait for Redis to be ready
    while True:
        try:
            client.ping()
            logger.info("Connected to Redis")
            break
        except redis.ConnectionError:
            logger.warning("Waiting for Redis...")
            time.sleep(1)
    
    logger.info(f"Listening on queue: {JOB_QUEUE_KEY}")
    
    while True:
        try:
            # Block and wait for a job (timeout: 0 = wait forever)
            result = client.brpop(JOB_QUEUE_KEY, timeout=5)
            
            if result is None:
                # Timeout - no job available, continue waiting
                continue
            
            queue_name, job_json = result
            
            try:
                job_data = json.loads(job_json)
                process_job(client, job_data)
            except json.JSONDecodeError as e:
                logger.error(f"Invalid job JSON: {e}")
                continue
                
        except redis.ConnectionError as e:
            logger.error(f"Redis connection lost: {e}")
            time.sleep(5)
            client = get_redis_client()
            
        except Exception as e:
            logger.error(f"Unexpected error in consumer loop: {e}")
            logger.error(traceback.format_exc())
            time.sleep(1)


if __name__ == "__main__":
    consumer_loop()
