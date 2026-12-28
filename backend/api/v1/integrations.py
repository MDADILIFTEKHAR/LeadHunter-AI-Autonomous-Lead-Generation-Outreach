import hmac
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db.models import (
    ApiCredential,
    FollowUp,
    Integration,
    Lead,
    RoleEnum,
    SuppressionRecord,
)
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context, require_role
from backend.security import encrypt_secret, mask_secret, verify_hmac_signature
from backend.services.audit import log_audit

router = APIRouter(prefix="/integrations", tags=["Integrations & Compliance"])


class SaveIntegrationRequest(BaseModel):
    provider: str = Field(pattern="^(openrouter|serpapi|smtp|whatsapp_cloud)$")
    enabled: bool = True
    config: Dict = Field(default_factory=dict)
    secrets: Dict[str, str] = Field(default_factory=dict)


class AddSuppressionRequest(BaseModel):
    channel: str = Field(default="email", pattern="^(email|whatsapp|all)$")
    value: str = Field(min_length=3, max_length=255)
    reason: str = Field(default="unsubscribe", max_length=160)


@router.get("")
def list_integrations(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)):
    rows = db.query(Integration).filter(Integration.workspace_id == ctx.workspace.id).all()
    creds = db.query(ApiCredential).filter(ApiCredential.workspace_id == ctx.workspace.id).all()
    cred_map: Dict[str, Dict[str, str]] = {}
    for c in creds:
        cred_map.setdefault(c.provider, {})[c.key_name] = c.masked_preview

    return {
        "integrations": [
            {
                "id": r.id,
                "provider": r.provider,
                "enabled": r.enabled,
                "status": r.status,
                "config": r.config,
                "secrets_configured": cred_map.get(r.provider, {}),
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ],
        "env_status": {
            "openrouter": bool(settings.OPENROUTER_API_KEY),
            "serpapi": bool(settings.SERPAPI_KEY),
            "smtp": bool(settings.SENDER_EMAIL and settings.GMAIL_APP_PASSWORD),
            "whatsapp_cloud": bool(settings.WHATSAPP_TOKEN and settings.WHATSAPP_PHONE_ID),
            "dry_run": settings.DRY_RUN,
        },
    }


@router.post("")
def save_integration(
    payload: SaveIntegrationRequest,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.ADMIN)),
    db: Session = Depends(get_db),
):
    integ = (
        db.query(Integration)
        .filter(Integration.workspace_id == ctx.workspace.id, Integration.provider == payload.provider)
        .first()
    )
    if not integ:
        integ = Integration(
            workspace_id=ctx.workspace.id,
            provider=payload.provider,
        )
        db.add(integ)
    integ.enabled = payload.enabled
    integ.config = payload.config
    integ.status = "configured" if payload.enabled else "disabled"

    for key_name, raw_val in payload.secrets.items():
        if not raw_val:
            continue
        existing = (
            db.query(ApiCredential)
            .filter(
                ApiCredential.workspace_id == ctx.workspace.id,
                ApiCredential.provider == payload.provider,
                ApiCredential.key_name == key_name,
            )
            .first()
        )
        if not existing:
            existing = ApiCredential(
                workspace_id=ctx.workspace.id,
                provider=payload.provider,
                key_name=key_name,
            )
            db.add(existing)
        existing.encrypted_value = encrypt_secret(raw_val.strip())
        existing.masked_preview = mask_secret(raw_val.strip())

    log_audit(
        db, "integration.updated", "integration",
        workspace_id=ctx.workspace.id, user_id=ctx.user.id,
        details={"provider": payload.provider, "enabled": payload.enabled},
    )
    db.commit()
    return {"provider": integ.provider, "status": integ.status, "enabled": integ.enabled}


@router.get("/suppressions")
def list_suppressions(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)):
    rows = (
        db.query(SuppressionRecord)
        .filter(SuppressionRecord.workspace_id == ctx.workspace.id)
        .order_by(SuppressionRecord.created_at.desc())
        .all()
    )
    return {
        "suppressions": [
            {
                "id": r.id,
                "channel": r.channel,
                "value": r.value,
                "reason": r.reason,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.post("/suppressions", status_code=status.HTTP_201_CREATED)
def add_suppression(
    payload: AddSuppressionRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    val = payload.value.strip().lower()
    existing = (
        db.query(SuppressionRecord)
        .filter(
            SuppressionRecord.workspace_id == ctx.workspace.id,
            SuppressionRecord.channel == payload.channel,
            SuppressionRecord.value == val,
        )
        .first()
    )
    if existing:
        return {"id": existing.id, "channel": existing.channel, "value": existing.value}

    rec = SuppressionRecord(
        workspace_id=ctx.workspace.id,
        channel=payload.channel,
        value=val,
        reason=payload.reason,
    )
    db.add(rec)

    # Cancel any pending follow-ups for matching leads
    leads = db.query(Lead).filter(Lead.workspace_id == ctx.workspace.id).all()
    for lead in leads:
        if (lead.email and lead.email.lower() == val) or (lead.phone and lead.phone.lower() == val):
            lead.status = "do_not_contact"
            db.query(FollowUp).filter(
                FollowUp.lead_id == lead.id, FollowUp.status == "scheduled"
            ).update({"status": "suppressed"})

    log_audit(
        db, "suppression.added", "suppression",
        workspace_id=ctx.workspace.id, user_id=ctx.user.id,
        details={"channel": payload.channel, "reason": payload.reason},
    )
    db.commit()
    db.refresh(rec)
    return {"id": rec.id, "channel": rec.channel, "value": rec.value, "reason": rec.reason}


@router.delete("/suppressions/{record_id}")
def delete_suppression(
    record_id: str,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.ADMIN)),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(SuppressionRecord)
        .filter(SuppressionRecord.id == record_id, SuppressionRecord.workspace_id == ctx.workspace.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Suppression record not found.")
    db.delete(rec)
    db.commit()
    return {"deleted": True}


@router.get("/webhooks/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
):
    if (
        hub_mode == "subscribe"
        and hub_verify_token
        and settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN
        and hmac.compare_digest(hub_verify_token, settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN)
    ):
        return Response(content=hub_challenge or "", media_type="text/plain")
    raise HTTPException(status_code=403, detail="Webhook verification failed.")


@router.post("/webhooks/whatsapp")
async def receive_whatsapp_webhook(request: Request):
    raw_body = await request.body()
    sig = request.headers.get("X-Hub-Signature-256", "")
    if not settings.WHATSAPP_APP_SECRET:
        if settings.ENVIRONMENT.lower() == "production":
            raise HTTPException(status_code=503, detail="Webhook secret not configured.")
    elif not verify_hmac_signature(raw_body, sig, settings.WHATSAPP_APP_SECRET):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")
    return {"received": True}
