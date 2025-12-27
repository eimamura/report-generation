"""Storage abstraction for PDF artifacts."""
import os
from typing import Optional

from app.logging import logger


class LocalStorage:
    """Local filesystem storage for PDF artifacts."""
    
    def __init__(self, base_path: str):
        self.base_path = base_path
        os.makedirs(base_path, exist_ok=True)
    
    def get_path(self, job_id: str) -> str:
        """Get the full path for a job's PDF file."""
        return os.path.join(self.base_path, f"{job_id}.pdf")
    
    def exists(self, job_id: str) -> bool:
        """Check if a PDF file exists for the given job."""
        return os.path.exists(self.get_path(job_id))
    
    def delete(self, job_id: str) -> bool:
        """Delete a PDF file."""
        path = self.get_path(job_id)
        if os.path.exists(path):
            os.remove(path)
            logger.info(f"Deleted PDF: {path}")
            return True
        return False


def get_storage() -> LocalStorage:
    """Get the configured storage backend."""
    storage_path = os.environ.get("PDF_STORAGE_PATH", "/data/pdfs")
    return LocalStorage(storage_path)
