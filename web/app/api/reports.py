"""Report API routes - Create, Status, Download."""
import os
from typing import Optional

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.core import settings, logger
from app.services import create_job, get_job_state

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportParams(BaseModel):
    """Parameters for report generation."""
    model_config = {"extra": "allow"}


class CreateReportRequest(BaseModel):
    """Request body for creating a report."""
    report_type: str = Field(..., description="Type of report to generate")
    params: ReportParams = Field(default_factory=ReportParams)


class CreateReportResponse(BaseModel):
    """Response for successful report creation."""
    job_id: str
    status_url: str
    ws_channel: str


class JobStatusResponse(BaseModel):
    """Response for job status query."""
    job_id: str
    status: str
    created_at: str
    updated_at: str
    download_url: Optional[str] = None
    error_message: Optional[str] = None


@router.post("", status_code=202, response_model=CreateReportResponse)
async def create_report(request: CreateReportRequest) -> CreateReportResponse:
    """
    Create a new report generation job.
    
    Returns immediately with job_id for tracking.
    The PDF will be generated asynchronously by a worker.
    """
    job = await create_job(
        report_type=request.report_type,
        params=request.params.model_dump(),
    )
    
    logger.info(
        "Report request accepted",
        extra={"job_id": job.job_id, "action": "request_accepted"}
    )
    
    return CreateReportResponse(
        job_id=job.job_id,
        status_url=f"/api/reports/{job.job_id}",
        ws_channel=f"report:{job.job_id}",
    )


@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_report_status(job_id: str) -> JobStatusResponse:
    """
    Get the status of a report generation job.
    
    Returns current status and download URL if completed.
    """
    job = await get_job_state(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    download_url = None
    if job.status == "SUCCEEDED":
        download_url = f"/api/reports/{job_id}/download"
    
    return JobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        created_at=job.created_at,
        updated_at=job.updated_at,
        download_url=download_url,
        error_message=job.error_message,
    )


@router.get("/{job_id}/download")
async def download_report(job_id: str) -> Response:
    """
    Download the generated PDF report.
    
    Returns 409 if the report is not ready yet.
    Returns 404 if the job doesn't exist.
    """
    job = await get_job_state(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status != "SUCCEEDED":
        raise HTTPException(
            status_code=409,
            detail=f"Report not ready. Current status: {job.status}"
        )
    
    if not job.artifact_path:
        raise HTTPException(status_code=500, detail="Artifact path not found")
    
    pdf_path = job.artifact_path
    
    if not os.path.exists(pdf_path):
        raise HTTPException(status_code=404, detail="PDF file not found")
    
    logger.info(
        "PDF download started",
        extra={"job_id": job_id, "action": "download_started"}
    )
    
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"report-{job_id}.pdf",
        headers={
            "Content-Disposition": f'attachment; filename="report-{job_id}.pdf"'
        }
    )
