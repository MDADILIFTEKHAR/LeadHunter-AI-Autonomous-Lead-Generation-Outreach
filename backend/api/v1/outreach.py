from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.db.models import Lead, MessageTemplate, OutreachMessage, RoleEnum
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context, require_role
from backend.services.audit import log_activity, log_audit
from backend.services.outreach import send_approved_message

router = APIRouter(prefix="/outreach", tags=["Outreach & Approval"])


class EditMessageRequest(BaseModel):
    subject: Optional[str] = Field(default=None, max_length=255)
    body: Optional[str] = Field(default=None, min_length=1, max_length=5000)
    recipient: Optional[str] = Field(default=None, max_length=255)


class RejectMessageRequest(BaseModel):
    reason: str = Field(default="Rejected during human review.", max_length=500)


class CreateTemplateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    channel: str = Field(pattern="^(email|whatsapp)$")
    industry: str = Field(default="General", max_length=120)
    language: str = Field(default="en", max_length=32)
    tone: str = Field(default="professional", max_length=40)
    subject: Optional[str] = Field(default=None, max_length=255)
    body: str = Field(min_length=5, max_length=5000)
    meta_template_name: Optional[str] = None
    is_meta_approved: bool = False


def _serialize_msg(m: OutreachMessage, lead_name: str = "") -> dict:
    return {
        "id": m.id,
        "lead_id": m.lead_id,
        "lead_name": lead_name,
        "campaign_id": m.campaign_id,
        "channel": m.channel,
        "direction": m.direction,
        "recipient": m.recipient,
        "subject": m.subject,
        "body": m.body,
        "tone": m.tone,
        "language": m.language,
        "ai_model": m.ai_model,
        "approval_status": m.approval_status,
        "approved_by": m.approved_by,
        "approved_at": m.approved_at.isoformat() if m.approved_at else None,
        "rejection_reason": m.rejection_reason,
        "delivery_status": m.delivery_status,
        "error_message": m.error_message,
        "sent_at": m.sent_at.isoformat() if m.sent_at else None,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _get_msg(db: Session, workspace_id: str, msg_id: str) -> OutreachMessage:
    m = db.query(OutreachMessage).filter(
        OutreachMessage.id == msg_id,
        OutreachMessage.workspace_id == workspace_id,
    ).first()
    if not m:
        raise HTTPException(status_code=404, detail="Outreach message not found.")
    return m


@router.get("/messages")
def list_messages(
    channel: Optional[str] = None,
    approval_status: Optional[str] = None,
    delivery_status: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    q = (
        db.query(OutreachMessage, Lead.business_name)
        .join(Lead, Lead.id == OutreachMessage.lead_id)
        .filter(OutreachMessage.workspace_id == ctx.workspace.id)
    )
    if channel:
        q = q.filter(OutreachMessage.channel == channel)
    if approval_status:
        q = q.filter(OutreachMessage.approval_status == approval_status)
    if delivery_status:
        q = q.filter(OutreachMessage.delivery_status == delivery_status)
    rows = q.order_by(OutreachMessage.created_at.desc()).limit(limit).all()
    return {"messages": [_serialize_msg(m, name) for m, name in rows]}


@router.patch("/messages/{msg_id}")
def edit_message(
    msg_id: str,
    payload: EditMessageRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    m = _get_msg(db, ctx.workspace.id, msg_id)
    if m.delivery_status in ("sent", "delivered", "dry_run_sent"):
        raise HTTPException(status_code=409, detail="Cannot edit a message that was already sent.")
    if payload.subject is not None:
        m.subject = payload.subject
    if payload.body is not None:
        m.body = payload.body
    if payload.recipient is not None:
        m.recipient = payload.recipient
    # Any edit resets approval to enforce fresh human review
    m.approval_status = "pending_approval"
    m.approved_by = None
    m.approved_at = None
    db.commit()
    db.refresh(m)
    return _serialize_msg(m)


@router.post("/approve/{msg_id}")
def approve_message(
    msg_id: str,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.MANAGER)),
    db: Session = Depends(get_db),
):
    m = _get_msg(db, ctx.workspace.id, msg_id)
    if m.delivery_status in ("sent", "delivered", "dry_run_sent"):
        raise HTTPException(status_code=409, detail="Message has already been delivered.")
    m.approval_status = "approved"
    m.approved_by = ctx.user.id
    m.approved_at = datetime.now(timezone.utc)
    m.rejection_reason = None
    log_activity(
        db, ctx.workspace.id, "outreach_approved",
        f"Approved {m.channel} outreach message.",
        lead_id=m.lead_id, actor_id=ctx.user.id,
    )
    log_audit(db, "outreach.approved", "outreach_message", workspace_id=ctx.workspace.id, user_id=ctx.user.id, resource_id=m.id)
    db.commit()
    db.refresh(m)
    return _serialize_msg(m)


@router.post("/reject/{msg_id}")
def reject_message(
    msg_id: str,
    payload: RejectMessageRequest,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.MANAGER)),
    db: Session = Depends(get_db),
):
    m = _get_msg(db, ctx.workspace.id, msg_id)
    m.approval_status = "rejected"
    m.rejection_reason = payload.reason
    m.approved_by = None
    m.approved_at = None
    log_audit(db, "outreach.rejected", "outreach_message", workspace_id=ctx.workspace.id, user_id=ctx.user.id, resource_id=m.id)
    db.commit()
    db.refresh(m)
    return _serialize_msg(m)


@router.post("/send/{msg_id}")
def send_message(
    msg_id: str,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.MANAGER)),
    db: Session = Depends(get_db),
):
    m = _get_msg(db, ctx.workspace.id, msg_id)
    if m.approval_status != "approved" or not m.approved_by:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Human approval is mandatory before sending outbound messages.",
        )
    updated = send_approved_message(db, ctx.workspace, m, actor_id=ctx.user.id)
    return _serialize_msg(updated)


@router.get("/templates")
def list_templates(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)):
    items = (
        db.query(MessageTemplate)
        .filter(MessageTemplate.workspace_id == ctx.workspace.id)
        .order_by(MessageTemplate.created_at.desc())
        .all()
    )
    return {
        "templates": [
            {
                "id": t.id, "name": t.name, "channel": t.channel,
                "industry": t.industry, "language": t.language, "tone": t.tone,
                "subject": t.subject, "body": t.body,
                "meta_template_name": t.meta_template_name,
                "is_meta_approved": t.is_meta_approved,
            }
            for t in items
        ]
    }


@router.post("/templates", status_code=status.HTTP_201_CREATED)
def create_template(
    payload: CreateTemplateRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    t = MessageTemplate(
        workspace_id=ctx.workspace.id,
        name=payload.name.strip(),
        channel=payload.channel,
        industry=payload.industry.strip(),
        language=payload.language.strip(),
        tone=payload.tone.strip(),
        subject=payload.subject,
        body=payload.body,
        meta_template_name=payload.meta_template_name,
        is_meta_approved=payload.is_meta_approved,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": t.id, "name": t.name, "channel": t.channel}
