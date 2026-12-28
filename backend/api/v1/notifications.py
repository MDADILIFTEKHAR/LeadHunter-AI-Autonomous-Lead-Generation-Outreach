from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.db.models import Notification
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)):
    items = (
        db.query(Notification)
        .filter(Notification.workspace_id == ctx.workspace.id)
        .order_by(Notification.created_at.desc())
        .limit(30)
        .all()
    )
    return {
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "level": n.level,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in items
        ],
        "unread_count": sum(1 for n in items if not n.is_read),
    }


@router.post("/{notification_id}/read")
def mark_read(
    notification_id: str,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    n = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.workspace_id == ctx.workspace.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}
