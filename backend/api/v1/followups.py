from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.db.models import FollowUp, Lead
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context
from backend.services.audit import log_activity

router = APIRouter(prefix="/followups", tags=["Follow-ups"])


class CreateFollowUpRequest(BaseModel):
    lead_id: str
    campaign_id: Optional[str] = None
    step_number: int = Field(default=1, ge=1, le=20)
    channel: str = Field(default="email", pattern="^(email|whatsapp)$")
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    scheduled_at: datetime
    notes: str = Field(default="", max_length=1000)


class UpdateFollowUpRequest(BaseModel):
    status: str = Field(pattern="^(scheduled|paused|cancelled|completed)$")


def _serialize(f: FollowUp, lead_name: str = "") -> dict:
    return {
        "id": f.id,
        "lead_id": f.lead_id,
        "lead_name": lead_name,
        "campaign_id": f.campaign_id,
        "step_number": f.step_number,
        "channel": f.channel,
        "timezone": f.timezone,
        "status": f.status,
        "scheduled_at": f.scheduled_at.isoformat() if f.scheduled_at else None,
        "executed_at": f.executed_at.isoformat() if f.executed_at else None,
        "retry_count": f.retry_count,
        "notes": f.notes,
    }


@router.get("")
def list_followups(
    status_filter: Optional[str] = None,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    q = (
        db.query(FollowUp, Lead.business_name)
        .join(Lead, Lead.id == FollowUp.lead_id)
        .filter(FollowUp.workspace_id == ctx.workspace.id)
    )
    if status_filter:
        q = q.filter(FollowUp.status == status_filter)
    rows = q.order_by(FollowUp.scheduled_at.asc()).all()
    return {"followups": [_serialize(f, name) for f, name in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
def schedule_followup(
    payload: CreateFollowUpRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = db.query(Lead).filter(Lead.id == payload.lead_id, Lead.workspace_id == ctx.workspace.id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    if lead.status == "do_not_contact":
        raise HTTPException(status_code=409, detail="Cannot schedule follow-up for Do Not Contact lead.")

    f = FollowUp(
        workspace_id=ctx.workspace.id,
        lead_id=lead.id,
        campaign_id=payload.campaign_id,
        step_number=payload.step_number,
        channel=payload.channel,
        timezone=payload.timezone,
        scheduled_at=payload.scheduled_at,
        notes=payload.notes,
        status="scheduled",
    )
    db.add(f)
    log_activity(
        db, ctx.workspace.id, "followup_scheduled",
        f"Scheduled follow-up #{payload.step_number} ({payload.channel}).",
        lead_id=lead.id, actor_id=ctx.user.id,
    )
    db.commit()
    db.refresh(f)
    return _serialize(f, lead.business_name)


@router.patch("/{followup_id}")
def update_followup(
    followup_id: str,
    payload: UpdateFollowUpRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    f = (
        db.query(FollowUp)
        .filter(FollowUp.id == followup_id, FollowUp.workspace_id == ctx.workspace.id)
        .first()
    )
    if not f:
        raise HTTPException(status_code=404, detail="Follow-up not found.")
    f.status = payload.status
    db.commit()
    db.refresh(f)
    return _serialize(f)
