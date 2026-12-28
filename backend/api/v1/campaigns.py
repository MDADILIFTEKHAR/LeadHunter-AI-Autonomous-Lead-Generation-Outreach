from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.db.models import Campaign, CampaignLead, Lead, OutreachMessage
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context
from backend.services.audit import log_audit

router = APIRouter(prefix="/campaigns", tags=["Campaigns"])


class CreateCampaignRequest(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    objective: str = Field(default="", max_length=1000)
    channels: List[str] = Field(default_factory=lambda: ["email"])
    schedule_rules: dict = Field(default_factory=dict)
    template_id: Optional[str] = None


class UpdateCampaignRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    objective: Optional[str] = Field(default=None, max_length=1000)
    channels: Optional[List[str]] = None
    status: Optional[str] = Field(default=None, pattern="^(draft|active|paused|stopped|completed)$")
    schedule_rules: Optional[dict] = None


class EnrollLeadsRequest(BaseModel):
    lead_ids: List[str] = Field(min_length=1)


def _campaign_metrics(db: Session, workspace_id: str, c: Campaign) -> dict:
    enrollments = (
        db.query(CampaignLead)
        .filter(CampaignLead.workspace_id == workspace_id, CampaignLead.campaign_id == c.id)
        .all()
    )
    msgs = (
        db.query(OutreachMessage)
        .filter(OutreachMessage.workspace_id == workspace_id, OutreachMessage.campaign_id == c.id)
        .all()
    )
    return {
        "total_prospects": len(enrollments),
        "approved_messages": sum(1 for m in msgs if m.approval_status == "approved"),
        "sent_messages": sum(1 for m in msgs if m.delivery_status in ("sent", "delivered", "dry_run_sent")),
        "delivered_messages": sum(1 for m in msgs if m.delivery_status == "delivered"),
        "failed_messages": sum(1 for m in msgs if m.delivery_status == "failed"),
        "replies": sum(1 for e in enrollments if e.replied),
        "positive_replies": sum(1 for e in enrollments if e.positive_reply),
        "conversions": sum(1 for e in enrollments if e.converted),
    }


def _serialize(db: Session, workspace_id: str, c: Campaign) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "objective": c.objective,
        "channels": c.channels,
        "status": c.status,
        "schedule_rules": c.schedule_rules,
        "template_id": c.template_id,
        "metrics": _campaign_metrics(db, workspace_id, c),
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _get_or_404(db: Session, workspace_id: str, campaign_id: str) -> Campaign:
    c = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.workspace_id == workspace_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    return c


@router.get("")
def list_campaigns(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)):
    items = (
        db.query(Campaign)
        .filter(Campaign.workspace_id == ctx.workspace.id)
        .order_by(Campaign.created_at.desc())
        .all()
    )
    return {"campaigns": [_serialize(db, ctx.workspace.id, c) for c in items]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_campaign(
    payload: CreateCampaignRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    c = Campaign(
        workspace_id=ctx.workspace.id,
        created_by=ctx.user.id,
        name=payload.name.strip(),
        objective=payload.objective.strip(),
        channels=payload.channels,
        schedule_rules=payload.schedule_rules,
        template_id=payload.template_id,
        status="draft",
    )
    db.add(c)
    log_audit(db, "campaign.create", "campaign", workspace_id=ctx.workspace.id, user_id=ctx.user.id)
    db.commit()
    db.refresh(c)
    return _serialize(db, ctx.workspace.id, c)


@router.get("/{campaign_id}")
def get_campaign(
    campaign_id: str,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    c = _get_or_404(db, ctx.workspace.id, campaign_id)
    return _serialize(db, ctx.workspace.id, c)


@router.patch("/{campaign_id}")
def update_campaign(
    campaign_id: str,
    payload: UpdateCampaignRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    c = _get_or_404(db, ctx.workspace.id, campaign_id)
    for field in ("name", "objective", "channels", "status", "schedule_rules"):
        val = getattr(payload, field)
        if val is not None:
            setattr(c, field, val)
    db.commit()
    db.refresh(c)
    return _serialize(db, ctx.workspace.id, c)


@router.post("/{campaign_id}/duplicate", status_code=status.HTTP_201_CREATED)
def duplicate_campaign(
    campaign_id: str,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    orig = _get_or_404(db, ctx.workspace.id, campaign_id)
    copy = Campaign(
        workspace_id=ctx.workspace.id,
        created_by=ctx.user.id,
        name=f"{orig.name} (Copy)",
        objective=orig.objective,
        channels=list(orig.channels or ["email"]),
        schedule_rules=dict(orig.schedule_rules or {}),
        template_id=orig.template_id,
        status="draft",
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    return _serialize(db, ctx.workspace.id, copy)


@router.post("/{campaign_id}/leads")
def enroll_leads(
    campaign_id: str,
    payload: EnrollLeadsRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    c = _get_or_404(db, ctx.workspace.id, campaign_id)
    valid_leads = (
        db.query(Lead)
        .filter(Lead.workspace_id == ctx.workspace.id, Lead.id.in_(payload.lead_ids))
        .all()
    )
    added = 0
    for lead in valid_leads:
        exists = (
            db.query(CampaignLead)
            .filter(CampaignLead.campaign_id == c.id, CampaignLead.lead_id == lead.id)
            .first()
        )
        if not exists:
            db.add(CampaignLead(workspace_id=ctx.workspace.id, campaign_id=c.id, lead_id=lead.id))
            added += 1
    db.commit()
    return {"added": added, "campaign_id": c.id}


@router.delete("/{campaign_id}/leads/{lead_id}")
def remove_lead_from_campaign(
    campaign_id: str,
    lead_id: str,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    row = (
        db.query(CampaignLead)
        .filter(
            CampaignLead.workspace_id == ctx.workspace.id,
            CampaignLead.campaign_id == campaign_id,
            CampaignLead.lead_id == lead_id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Lead not enrolled in campaign.")
    db.delete(row)
    db.commit()
    return {"removed": True}
