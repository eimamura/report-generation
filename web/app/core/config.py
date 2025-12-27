"""Configuration module for the web service."""
import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    redis_url: str = "redis://localhost:6379"
    pdf_storage_path: str = "/data/pdfs"
    
    # Redis keys
    job_queue_key: str = "report:queue"
    job_state_prefix: str = "report:job:"
    events_channel: str = "report:events"
    
    # Job settings
    job_ttl_seconds: int = 86400  # 24 hours
    
    class Config:
        env_file = ".env"


settings = Settings()
