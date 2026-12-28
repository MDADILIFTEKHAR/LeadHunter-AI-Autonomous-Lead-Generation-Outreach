from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.db.models import ApiCredential, Lead, LeadAnalysis, OutreachMessage
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context
from backend.security import decrypt_secret
from backend.services.audit import log_activity
from backend.services.intelligence import analyze_lead, generate_outreach_draft
from backend.services.scoring import score_and_persist_lead

router = APIRouter(prefix="/ai", tags=["AI Intelligence & Scoring"])


class GenerateOutreachRequest(BaseModel):
    channel: str = Field(default="email", pattern="^(email|whatsapp)$")
    tone: str = Field(default="professional", max_length=40)
    language: str = Field(default="en", max_length=32)
    campaign_id: Optional[str] = None


def _get_openrouter_key(db: Session, workspace_id: str) -> Optional[str]:
    cred = (
        db.query(ApiCredential)
        .filter(
            ApiCredential.workspace_id == workspace_id,
            ApiCredential.provider == "openrouter",
            ApiCredential.key_name == "api_key",
        )
        .first()
    )
    return decrypt_secret(cred.encrypted_value) if cred else None


def _get_lead(db: Session, workspace_id: str, lead_id: str) -> Lead:
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.workspace_id == workspace_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    return lead


@router.post("/analyze/{lead_id}")
def analyze_single_lead(
    lead_id: str,
    use_ai: bool = True,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = _get_lead(db, ctx.workspace.id, lead_id)
    api_key = _get_openrouter_key(db, ctx.workspace.id)
    analysis = analyze_lead(db, ctx.workspace, lead, api_key_override=api_key, use_ai=use_ai)
    score = score_and_persist_lead(db, ctx.workspace, lead)
    log_activity(
        db, ctx.workspace.id, "ai_analyzed",
        f"Business intelligence generated ({analysis.analysis_source}). Score: {score.total_score} ({score.tier}).",
        lead_id=lead.id, actor_id=ctx.user.id,
    )
    db.commit()
    db.refresh(analysis)
    return {
        "analysis": {
            "id": analysis.id,
            "model_used": analysis.model_used,
            "analysis_source": analysis.analysis_source,
            "verified_signals": analysis.verified_signals,
            "business_overview": analysis.business_overview,
            "weaknesses": analysis.weaknesses,
            "opportunities": analysis.opportunities,
            "recommended_services": analysis.recommended_services,
            "suggested_approach": analysis.suggested_approach,
            "outreach_strategy": analysis.outreach_strategy,
            "confidence_score": analysis.confidence_score,
            "evidence": analysis.evidence,
        },
        "score": {
            "total_score": score.total_score,
            "tier": score.tier,
            "factors": score.factors,
            "reason_summary": score.reason_summary,
            "suggested_next_action": score.suggested_next_action,
        },
    }


@router.post("/score/{lead_id}")
def score_single_lead(
    lead_id: str,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = _get_lead(db, ctx.workspace.id, lead_id)
    score = score_and_persist_lead(db, ctx.workspace, lead)
    db.commit()
    db.refresh(score)
    return {
        "lead_id": lead.id,
        "total_score": score.total_score,
        "tier": score.tier,
        "factors": score.factors,
        "weights_used": score.weights_used,
        "reason_summary": score.reason_summary,
        "suggested_next_action": score.suggested_next_action,
    }


@router.post("/generate-outreach/{lead_id}")
def generate_outreach(
    lead_id: str,
    payload: GenerateOutreachRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = _get_lead(db, ctx.workspace.id, lead_id)
    analysis = (
        db.query(LeadAnalysis)
        .filter(LeadAnalysis.lead_id == lead.id, LeadAnalysis.workspace_id == ctx.workspace.id)
        .order_by(LeadAnalysis.created_at.desc())
        .first()
    )
    api_key = _get_openrouter_key(db, ctx.workspace.id)
    draft = generate_outreach_draft(
        workspace=ctx.workspace,
        lead=lead,
        analysis=analysis,
        channel=payload.channel,
        tone=payload.tone,
        language=payload.language,
        api_key_override=api_key,
    )
    recipient = lead.email if payload.channel == "email" else lead.phone
    msg = OutreachMessage(
        workspace_id=ctx.workspace.id,
        lead_id=lead.id,
        campaign_id=payload.campaign_id,
        channel=payload.channel,
        direction="outbound",
        recipient=recipient or "",
        subject=draft["subject"],
        body=draft["body"],
        tone=payload.tone,
        language=payload.language,
        ai_model=draft["ai_model"],
        approval_status="pending_approval",  # MANDATORY HUMAN APPROVAL GATE
        delivery_status="unsent",
    )
    db.add(msg)
    log_activity(
        db, ctx.workspace.id, "outreach_draft_generated",
        f"Generated {payload.channel} draft (awaiting human approval).",
        lead_id=lead.id, actor_id=ctx.user.id,
    )
    db.commit()
    db.refresh(msg)
    return {
        "id": msg.id,
        "lead_id": msg.lead_id,
        "channel": msg.channel,
        "recipient": msg.recipient,
        "subject": msg.subject,
        "body": msg.body,
        "ai_model": msg.ai_model,
        "approval_status": msg.approval_status,
        "delivery_status": msg.delivery_status,
        "created_at": msg.created_at.isoformat(),
    }
