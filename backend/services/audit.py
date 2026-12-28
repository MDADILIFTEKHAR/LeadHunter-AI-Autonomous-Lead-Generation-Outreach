from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from backend.db.models import Activity, AuditLog, Notification


def log_audit(
    db: Session,
    action: str,
    resource_type: str,
    workspace_id: Optional[str] = None,
    user_id: Optional[str] = None,
    resource_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        workspace_id=workspace_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


def log_activity(
    db: Session,
    workspace_id: str,
    activity_type: str,
    description: str,
    lead_id: Optional[str] = None,
    actor_id: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Activity:
    entry = Activity(
        workspace_id=workspace_id,
        lead_id=lead_id,
        actor_id=actor_id,
        activity_type=activity_type,
        description=description,
        meta=meta or {},
    )
    db.add(entry)
    return entry


def create_notification(
    db: Session,
    workspace_id: str,
    title: str,
    message: str,
    level: str = "info",
    user_id: Optional[str] = None,
) -> Notification:
    entry = Notification(
        workspace_id=workspace_id,
        user_id=user_id,
        title=title,
        message=message,
        level=level,
    )
    db.add(entry)
    return entry
