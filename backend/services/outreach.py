import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db.models import Lead, OutreachMessage, SuppressionRecord, Workspace
from backend.services.audit import log_activity, log_audit
from processing.normalize import normalize_phone


def is_suppressed(db: Session, workspace_id: str, channel: str, value: Optional[str]) -> bool:
    if not value:
        return False
    val = value.strip().lower()
    candidates = [val]
    if channel in ("whatsapp", "all"):
        norm_phone = normalize_phone(value)
        if norm_phone and norm_phone not in candidates:
            candidates.append(norm_phone)
    row = (
        db.query(SuppressionRecord)
        .filter(
            SuppressionRecord.workspace_id == workspace_id,
            SuppressionRecord.channel.in_([channel, "all"]),
            SuppressionRecord.value.in_(candidates),
        )
        .first()
    )
    return row is not None


def send_approved_message(
    db: Session,
    workspace: Workspace,
    message: OutreachMessage,
    actor_id: Optional[str] = None,
    force_dry_run: Optional[bool] = None,
) -> OutreachMessage:
    """
    Executes outbound delivery ONLY if:
      1. Human approval has been explicitly granted (approval_status == 'approved').
      2. Recipient is not suppressed / opted out / Do Not Contact.
      3. Message has not already been delivered (idempotency guard).
    """
    if message.approval_status != "approved" or not message.approved_by:
        raise ValueError("APPROVAL_REQUIRED: Human approval is mandatory before sending.")

    if message.delivery_status in ("sent", "delivered", "dry_run_sent"):
        return message  # Idempotent no-op

    lead = db.get(Lead, message.lead_id)
    if not lead or lead.workspace_id != workspace.id:
        raise ValueError("Lead not found in workspace.")

    if lead.status == "do_not_contact":
        message.delivery_status = "suppressed"
        message.error_message = "Lead is marked Do Not Contact."
        db.commit()
        return message

    recipient = (message.recipient or (lead.email if message.channel == "email" else lead.phone) or "").strip()
    if not recipient:
        message.delivery_status = "failed"
        message.error_message = f"No recipient address for channel '{message.channel}'."
        db.commit()
        return message

    if is_suppressed(db, workspace.id, message.channel, recipient):
        message.delivery_status = "suppressed"
        message.error_message = "Recipient is on the workspace suppression list."
        db.commit()
        return message

    message.recipient = recipient
    dry_run = settings.DRY_RUN if force_dry_run is None else force_dry_run

    if dry_run:
        message.delivery_status = "dry_run_sent"
        message.sent_at = datetime.now(timezone.utc)
        lead.last_contacted_at = message.sent_at
        if lead.status in ("new", "analyzed", "qualified"):
            lead.status = "contacted"
        log_activity(
            db, workspace.id, "outreach_dry_run",
            f"DRY RUN {message.channel} queued to {recipient}.",
            lead_id=lead.id, actor_id=actor_id,
        )
        log_audit(
            db, "outreach.dry_run_sent", "outreach_message",
            workspace_id=workspace.id, user_id=actor_id, resource_id=message.id,
        )
        db.commit()
        return message

    try:
        if message.channel == "email":
            if not settings.SENDER_EMAIL or not settings.GMAIL_APP_PASSWORD:
                raise RuntimeError("Email SMTP credentials are not configured.")
            mime = MIMEMultipart()
            mime["From"] = settings.SENDER_EMAIL
            mime["To"] = recipient
            mime["Subject"] = message.subject or f"Message from {workspace.name}"
            mime.attach(MIMEText(message.body, "plain", "utf-8"))
            if settings.SMTP_USE_SSL:
                with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                    server.login(settings.SENDER_EMAIL, settings.GMAIL_APP_PASSWORD)
                    server.send_message(mime)
            else:
                with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                    server.starttls()
                    server.login(settings.SENDER_EMAIL, settings.GMAIL_APP_PASSWORD)
                    server.send_message(mime)
            message.delivery_status = "sent"
        elif message.channel == "whatsapp":
            if not settings.WHATSAPP_TOKEN or not settings.WHATSAPP_PHONE_ID:
                raise RuntimeError("WhatsApp Business Cloud API credentials are not configured.")
            digits = "".join(ch for ch in recipient if ch.isdigit())
            formatted = digits if len(digits) > 10 else f"91{digits}"
            url = f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/{settings.WHATSAPP_PHONE_ID}/messages"
            headers = {
                "Authorization": f"Bearer {settings.WHATSAPP_TOKEN}",
                "Content-Type": "application/json",
            }
            if message.meta_template_name:
                payload = {
                    "messaging_product": "whatsapp",
                    "to": formatted,
                    "type": "template",
                    "template": {"name": message.meta_template_name, "language": {"code": message.language or "en"}},
                }
            else:
                payload = {
                    "messaging_product": "whatsapp",
                    "to": formatted,
                    "type": "text",
                    "text": {"body": message.body},
                }
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(url, headers=headers, json=payload)
                if resp.status_code not in (200, 201):
                    raise RuntimeError(f"WhatsApp API error {resp.status_code}: {resp.text[:250]}")
                data = resp.json()
                msgs = data.get("messages") or []
                if msgs:
                    message.provider_message_id = msgs[0].get("id")
            message.delivery_status = "sent"
        else:
            raise ValueError(f"Unsupported channel: {message.channel}")

        message.sent_at = datetime.now(timezone.utc)
        lead.last_contacted_at = message.sent_at
        if lead.status in ("new", "analyzed", "qualified"):
            lead.status = "contacted"
        log_activity(
            db, workspace.id, "outreach_sent",
            f"Sent approved {message.channel} message to {recipient}.",
            lead_id=lead.id, actor_id=actor_id,
        )
        log_audit(
            db, "outreach.sent", "outreach_message",
            workspace_id=workspace.id, user_id=actor_id, resource_id=message.id,
        )
    except Exception as exc:
        message.delivery_status = "failed"
        message.error_message = str(exc)[:400]
        log_activity(
            db, workspace.id, "outreach_failed",
            f"Failed {message.channel} send to {recipient}: {message.error_message}",
            lead_id=lead.id, actor_id=actor_id,
        )

    db.commit()
    return message
