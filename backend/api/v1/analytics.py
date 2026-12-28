from collections import Counter

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.db.models import (
    Activity,
    AuditLog,
    Campaign,
    Lead,
    OutreachMessage,
    RoleEnum,
)
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context, require_role

router = APIRouter(prefix="/analytics", tags=["Analytics & Reporting"])


@router.get("/overview")
def analytics_overview(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)):
    ws_id = ctx.workspace.id
    leads = db.query(Lead).filter(Lead.workspace_id == ws_id).all()
    campaigns = db.query(Campaign).filter(Campaign.workspace_id == ws_id).all()
    messages = db.query(OutreachMessage).filter(OutreachMessage.workspace_id == ws_id).all()
    activities = (
        db.query(Activity)
        .filter(Activity.workspace_id == ws_id)
        .order_by(Activity.created_at.desc())
        .limit(15)
        .all()
    )

    total_leads = len(leads)
    new_leads = sum(1 for l in leads if l.status == "new")
    qualified_leads = sum(1 for l in leads if l.status in ("qualified", "contacted", "interested", "meeting_scheduled", "converted"))
    hot_leads = sum(1 for l in leads if l.lead_tier == "HOT")
    warm_leads = sum(1 for l in leads if l.lead_tier == "WARM")
    cold_leads = sum(1 for l in leads if l.lead_tier == "COLD")
    converted = sum(1 for l in leads if l.status == "converted")

    active_campaigns = sum(1 for c in campaigns if c.status == "active")
    emails_sent = sum(1 for m in messages if m.channel == "email" and m.delivery_status in ("sent", "delivered", "dry_run_sent"))
    wa_sent = sum(1 for m in messages if m.channel == "whatsapp" and m.delivery_status in ("sent", "delivered", "dry_run_sent"))
    pending_approvals = sum(1 for m in messages if m.approval_status == "pending_approval")
    replies = sum(1 for m in messages if m.direction == "inbound" or m.delivery_status == "replied")
    conversion_rate = round((converted / total_leads) * 100, 1) if total_leads else 0.0

    source_counts = Counter(l.source or "unknown" for l in leads)
    industry_counts = Counter(l.category or "General" for l in leads)
    status_counts = Counter(l.status for l in leads)
    date_counts = Counter(l.created_at.strftime("%Y-%m-%d") for l in leads if l.created_at)

    return {
        "kpis": {
            "total_leads": total_leads,
            "new_leads": new_leads,
            "qualified_leads": qualified_leads,
            "hot_leads": hot_leads,
            "warm_leads": warm_leads,
            "cold_leads": cold_leads,
            "active_campaigns": active_campaigns,
            "emails_sent": emails_sent,
            "whatsapp_sent": wa_sent,
            "pending_approvals": pending_approvals,
            "replies_received": replies,
            "converted_leads": converted,
            "conversion_rate": conversion_rate,
        },
        "tier_distribution": [
            {"tier": "HOT", "count": hot_leads},
            {"tier": "WARM", "count": warm_leads},
            {"tier": "COLD", "count": cold_leads},
        ],
        "source_distribution": [{"source": k, "count": v} for k, v in source_counts.most_common(10)],
        "industry_distribution": [{"industry": k, "count": v} for k, v in industry_counts.most_common(10)],
        "status_distribution": [{"status": k, "count": v} for k, v in status_counts.most_common()],
        "lead_acquisition_trend": [{"date": k, "count": v} for k, v in sorted(date_counts.items())[-30:]],
        "recent_activities": [
            {
                "id": a.id,
                "activity_type": a.activity_type,
                "description": a.description,
                "lead_id": a.lead_id,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in activities
        ],
    }


@router.get("/campaigns")
def analytics_campaigns(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)):
    ws_id = ctx.workspace.id
    campaigns = db.query(Campaign).filter(Campaign.workspace_id == ws_id).all()
    results = []
    for c in campaigns:
        msgs = db.query(OutreachMessage).filter(OutreachMessage.campaign_id == c.id, OutreachMessage.workspace_id == ws_id).all()
        results.append({
            "campaign_id": c.id,
            "name": c.name,
            "status": c.status,
            "channels": c.channels,
            "total_messages": len(msgs),
            "approved": sum(1 for m in msgs if m.approval_status == "approved"),
            "sent": sum(1 for m in msgs if m.delivery_status in ("sent", "delivered", "dry_run_sent")),
            "failed": sum(1 for m in msgs if m.delivery_status == "failed"),
        })
    return {"campaigns": results}


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.ADMIN)),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.workspace_id == ctx.workspace.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "logs": [
            {
                "id": l.id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "user_id": l.user_id,
                "details": l.details,
                "ip_address": l.ip_address,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
    }
