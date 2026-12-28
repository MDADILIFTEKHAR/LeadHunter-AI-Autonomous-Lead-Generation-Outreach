from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.db.models import ApiCredential, DiscoveryJob
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context
from backend.security import decrypt_secret
from backend.services.discovery import run_serpapi_discovery

router = APIRouter(prefix="/discovery", tags=["Lead Discovery"])


class DiscoverySearchRequest(BaseModel):
    category: str = Field(min_length=2, max_length=120)
    location: str = Field(min_length=2, max_length=160)
    country: str = Field(default="India", max_length=100)
    state: str = Field(default="", max_length=100)
    max_results: int = Field(default=10, ge=1, le=50)
    website_filter: str = Field(default="any", pattern="^(any|with_website|without_website)$")


def _serialize_job(job: DiscoveryJob) -> dict:
    return {
        "id": job.id,
        "provider": job.provider,
        "query_params": job.query_params,
        "status": job.status,
        "found_count": job.found_count,
        "saved_count": job.saved_count,
        "duplicates_removed": job.duplicates_removed,
        "error_message": job.error_message,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


def _get_workspace_serpapi_key(db: Session, workspace_id: str) -> Optional[str]:
    cred = (
        db.query(ApiCredential)
        .filter(
            ApiCredential.workspace_id == workspace_id,
            ApiCredential.provider == "serpapi",
            ApiCredential.key_name == "api_key",
        )
        .first()
    )
    if cred:
        return decrypt_secret(cred.encrypted_value)
    return None


@router.post("/search")
def search_leads(
    payload: DiscoverySearchRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    key_override = _get_workspace_serpapi_key(db, ctx.workspace.id)
    result = run_serpapi_discovery(
        db=db,
        workspace=ctx.workspace,
        user_id=ctx.user.id,
        category=payload.category.strip(),
        location=payload.location.strip(),
        country=payload.country.strip(),
        state=payload.state.strip(),
        max_results=payload.max_results,
        website_filter=payload.website_filter,
        api_key_override=key_override,
    )
    job = result["job"]
    leads = result["leads"]
    return {
        "job": _serialize_job(job),
        "leads": [
            {
                "id": l.id,
                "business_name": l.business_name,
                "category": l.category,
                "city": l.city,
                "address": l.address,
                "phone": l.phone,
                "website_url": l.website_url,
                "website_status": l.website_status,
                "rating": l.rating,
                "review_count": l.review_count,
                "lead_score": l.lead_score,
                "lead_tier": l.lead_tier,
                "status": l.status,
                "google_maps_url": l.google_maps_url,
            }
            for l in leads
        ],
    }


@router.get("/jobs")
def list_jobs(
    limit: int = 20,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    jobs = (
        db.query(DiscoveryJob)
        .filter(DiscoveryJob.workspace_id == ctx.workspace.id)
        .order_by(DiscoveryJob.created_at.desc())
        .limit(limit)
        .all()
    )
    return {"jobs": [_serialize_job(j) for j in jobs]}


@router.get("/jobs/{job_id}")
def get_job(
    job_id: str,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    job = (
        db.query(DiscoveryJob)
        .filter(DiscoveryJob.id == job_id, DiscoveryJob.workspace_id == ctx.workspace.id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Discovery job not found.")
    return _serialize_job(job)
