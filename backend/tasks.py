from datetime import datetime, timezone

from backend.celery_app import celery_app
from backend.db.models import FollowUp, Lead, OutreachMessage, Workspace
from backend.db.session import SessionLocal
from backend.services.intelligence import analyze_lead, generate_outreach_draft
from backend.services.outreach import is_suppressed, send_approved_message
from backend.services.scoring import score_and_persist_lead


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def task_analyze_lead(self, workspace_id: str, lead_id: str):
    db = SessionLocal()
    try:
        ws = db.get(Workspace, workspace_id)
        lead = db.get(Lead, lead_id)
        if not ws or not lead or lead.workspace_id != workspace_id:
            return {"status": "not_found"}
        analysis = analyze_lead(db, ws, lead)
        score = score_and_persist_lead(db, ws, lead)
        db.commit()
        return {"status": "ok", "score": score.total_score, "tier": score.tier, "source": analysis.analysis_source}
    except Exception as exc:
        db.rollback()
        raise self.retry(exc=exc)
    finally:
        db.close()


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60)
def task_send_approved_message(self, workspace_id: str, message_id: str):
    db = SessionLocal()
    try:
        ws = db.get(Workspace, workspace_id)
        msg = db.get(OutreachMessage, message_id)
        if not ws or not msg or msg.workspace_id != workspace_id:
            return {"status": "not_found"}
        send_approved_message(db, ws, msg)
        return {"status": msg.delivery_status, "message_id": msg.id}
    except ValueError as exc:
        return {"status": "blocked", "reason": str(exc)}
    except Exception as exc:
        db.rollback()
        raise self.retry(exc=exc)
    finally:
        db.close()


@celery_app.task
def process_due_followups():
    """
    Periodic task: creates follow-up drafts (status=pending_approval) for due follow-ups.
    Respects suppression lists and Do Not Contact statuses.
    NEVER bypasses human approval.
    """
    db = SessionLocal()
    processed = 0
    now = datetime.now(timezone.utc)
    try:
        due = (
            db.query(FollowUp)
            .filter(FollowUp.status == "scheduled", FollowUp.scheduled_at <= now)
            .limit(100)
            .all()
        )
        for fu in due:
            lead = db.get(Lead, fu.lead_id)
            ws = db.get(Workspace, fu.workspace_id)
            if not lead or not ws:
                fu.status = "cancelled"
                continue
            target = lead.email if fu.channel == "email" else lead.phone
            if lead.status == "do_not_contact" or is_suppressed(db, ws.id, fu.channel, target):
                fu.status = "suppressed"
                continue
            draft = generate_outreach_draft(ws, lead, None, channel=fu.channel)
            msg = OutreachMessage(
                workspace_id=ws.id,
                lead_id=lead.id,
                campaign_id=fu.campaign_id,
                channel=fu.channel,
                direction="outbound",
                recipient=target or "",
                subject=f"Follow-up: {draft['subject']}" if draft["subject"] else None,
                body=draft["body"],
                ai_model=draft["ai_model"],
                approval_status="pending_approval",  # Human approval required
                delivery_status="unsent",
                idempotency_key=f"fu-{fu.id}",
            )
            db.add(msg)
            db.flush()
            fu.message_id = msg.id
            fu.status = "completed"
            fu.executed_at = now
            processed += 1
        db.commit()
        return {"processed": processed}
    finally:
        db.close()
