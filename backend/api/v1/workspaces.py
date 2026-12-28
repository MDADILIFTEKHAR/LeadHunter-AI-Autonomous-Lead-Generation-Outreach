import re
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.db.models import (
    DEFAULT_SCORING_WEIGHTS,
    Lead,
    RoleEnum,
    User,
    Workspace,
    WorkspaceMembership,
)
from backend.db.session import get_db
from backend.deps.auth import (
    ROLE_RANK,
    WorkspaceContext,
    get_current_user,
    get_workspace_context,
    require_role,
)
from backend.services.audit import log_audit
from backend.services.export import leads_to_csv

router = APIRouter(prefix="/workspaces", tags=["Workspaces & Team"])


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)


class UpdateWorkspaceRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    timezone: Optional[str] = Field(default=None, max_length=64)
    default_ai_model: Optional[str] = Field(default=None, max_length=128)
    data_retention_days: Optional[int] = Field(default=None, ge=7, le=3650)
    scoring_weights: Optional[Dict[str, int]] = None


class AddMemberRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    role: RoleEnum = RoleEnum.SALES_REP


class UpdateMemberRoleRequest(BaseModel):
    role: RoleEnum


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"


@router.get("")
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.is_super_admin:
        all_ws = db.query(Workspace).order_by(Workspace.created_at.desc()).all()
        return {
            "workspaces": [
                {
                    "id": w.id,
                    "name": w.name,
                    "slug": w.slug,
                    "timezone": w.timezone,
                    "role": RoleEnum.SUPER_ADMIN.value,
                    "scoring_weights": w.scoring_weights,
                    "default_ai_model": w.default_ai_model,
                }
                for w in all_ws
            ]
        }
    memberships = db.query(WorkspaceMembership).filter(WorkspaceMembership.user_id == user.id).all()
    items = []
    for m in memberships:
        w = db.get(Workspace, m.workspace_id)
        if w:
            items.append({
                "id": w.id,
                "name": w.name,
                "slug": w.slug,
                "timezone": w.timezone,
                "role": m.role,
                "scoring_weights": w.scoring_weights,
                "default_ai_model": w.default_ai_model,
            })
    return {"workspaces": items}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: CreateWorkspaceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base = _slugify(payload.name)
    slug = base
    idx = 1
    while db.query(Workspace).filter(Workspace.slug == slug).first():
        idx += 1
        slug = f"{base}-{idx}"
    ws = Workspace(name=payload.name.strip(), slug=slug, timezone=payload.timezone)
    db.add(ws)
    db.flush()
    db.add(WorkspaceMembership(user_id=user.id, workspace_id=ws.id, role=RoleEnum.WORKSPACE_OWNER.value))
    log_audit(db, "workspace.create", "workspace", workspace_id=ws.id, user_id=user.id, resource_id=ws.id)
    db.commit()
    db.refresh(ws)
    return {
        "id": ws.id,
        "name": ws.name,
        "slug": ws.slug,
        "timezone": ws.timezone,
        "scoring_weights": ws.scoring_weights,
    }


@router.get("/current")
def get_current_workspace(ctx: WorkspaceContext = Depends(get_workspace_context)):
    w = ctx.workspace
    return {
        "id": w.id,
        "name": w.name,
        "slug": w.slug,
        "timezone": w.timezone,
        "role": ctx.role,
        "scoring_weights": w.scoring_weights or DEFAULT_SCORING_WEIGHTS,
        "default_ai_model": w.default_ai_model,
        "data_retention_days": w.data_retention_days,
    }


@router.patch("/current")
def update_current_workspace(
    payload: UpdateWorkspaceRequest,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.ADMIN)),
    db: Session = Depends(get_db),
):
    w = ctx.workspace
    if payload.name is not None:
        w.name = payload.name.strip()
    if payload.timezone is not None:
        w.timezone = payload.timezone.strip()
    if payload.default_ai_model is not None:
        w.default_ai_model = payload.default_ai_model.strip()
    if payload.data_retention_days is not None:
        w.data_retention_days = payload.data_retention_days
    if payload.scoring_weights is not None:
        merged = dict(DEFAULT_SCORING_WEIGHTS)
        for k, v in payload.scoring_weights.items():
            if k in merged and v >= 0:
                merged[k] = v
        w.scoring_weights = merged

    log_audit(db, "workspace.update", "workspace", workspace_id=w.id, user_id=ctx.user.id, resource_id=w.id)
    db.commit()
    db.refresh(w)
    return {
        "id": w.id,
        "name": w.name,
        "timezone": w.timezone,
        "default_ai_model": w.default_ai_model,
        "data_retention_days": w.data_retention_days,
        "scoring_weights": w.scoring_weights,
    }


@router.get("/members")
def list_members(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)):
    rows = (
        db.query(WorkspaceMembership, User)
        .join(User, User.id == WorkspaceMembership.user_id)
        .filter(WorkspaceMembership.workspace_id == ctx.workspace.id)
        .order_by(WorkspaceMembership.created_at.asc())
        .all()
    )
    return {
        "members": [
            {
                "membership_id": m.id,
                "user_id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": m.role,
                "joined_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m, u in rows
        ]
    }


@router.post("/members", status_code=status.HTTP_201_CREATED)
def add_member(
    payload: AddMemberRequest,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.ADMIN)),
    db: Session = Depends(get_db),
):
    if payload.role == RoleEnum.SUPER_ADMIN and not ctx.user.is_super_admin:
        raise HTTPException(status_code=403, detail="Only Super Admins can assign super_admin.")
    if ROLE_RANK.get(payload.role.value, 0) > ROLE_RANK.get(ctx.role, 0):
        raise HTTPException(status_code=403, detail="Cannot assign a role higher than your own.")
    target = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not target:
        raise HTTPException(status_code=404, detail="User must register an account before joining.")
    existing = (
        db.query(WorkspaceMembership)
        .filter(WorkspaceMembership.user_id == target.id, WorkspaceMembership.workspace_id == ctx.workspace.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="User is already a member of this workspace.")

    m = WorkspaceMembership(user_id=target.id, workspace_id=ctx.workspace.id, role=payload.role.value)
    db.add(m)
    log_audit(
        db, "workspace.member_added", "membership",
        workspace_id=ctx.workspace.id, user_id=ctx.user.id,
        details={"member_email": target.email, "role": payload.role.value},
    )
    db.commit()
    return {"membership_id": m.id, "user_id": target.id, "email": target.email, "role": m.role}


@router.patch("/members/{membership_id}")
def update_member_role(
    membership_id: str,
    payload: UpdateMemberRoleRequest,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.ADMIN)),
    db: Session = Depends(get_db),
):
    m = (
        db.query(WorkspaceMembership)
        .filter(WorkspaceMembership.id == membership_id, WorkspaceMembership.workspace_id == ctx.workspace.id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Membership not found.")
    if payload.role == RoleEnum.SUPER_ADMIN and not ctx.user.is_super_admin:
        raise HTTPException(status_code=403, detail="Only Super Admins can assign super_admin.")
    if ROLE_RANK.get(payload.role.value, 0) > ROLE_RANK.get(ctx.role, 0):
        raise HTTPException(status_code=403, detail="Cannot assign a role higher than your own.")
    if ROLE_RANK.get(m.role, 0) > ROLE_RANK.get(ctx.role, 0):
        raise HTTPException(status_code=403, detail="Cannot modify a member with a higher role than your own.")
    m.role = payload.role.value
    log_audit(
        db, "workspace.member_role_updated", "membership",
        workspace_id=ctx.workspace.id, user_id=ctx.user.id, resource_id=m.id,
        details={"new_role": m.role},
    )
    db.commit()
    return {"membership_id": m.id, "role": m.role}


@router.delete("/members/{membership_id}")
def remove_member(
    membership_id: str,
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.ADMIN)),
    db: Session = Depends(get_db),
):
    m = (
        db.query(WorkspaceMembership)
        .filter(WorkspaceMembership.id == membership_id, WorkspaceMembership.workspace_id == ctx.workspace.id)
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Membership not found.")
    if m.user_id == ctx.user.id and m.role == RoleEnum.WORKSPACE_OWNER.value:
        raise HTTPException(status_code=400, detail="Workspace owner cannot remove themselves.")
    db.delete(m)
    log_audit(db, "workspace.member_removed", "membership", workspace_id=ctx.workspace.id, user_id=ctx.user.id, resource_id=membership_id)
    db.commit()
    return {"removed": True}


@router.get("/export-data")
def export_workspace_data(
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.WORKSPACE_OWNER)),
    db: Session = Depends(get_db),
):
    leads = db.query(Lead).filter(Lead.workspace_id == ctx.workspace.id).all()
    log_audit(db, "workspace.data_export", "workspace", workspace_id=ctx.workspace.id, user_id=ctx.user.id)
    db.commit()
    return {
        "workspace_id": ctx.workspace.id,
        "workspace_name": ctx.workspace.name,
        "leads_count": len(leads),
        "leads_csv": leads_to_csv(leads),
    }


@router.delete("/current")
def delete_current_workspace(
    ctx: WorkspaceContext = Depends(require_role(RoleEnum.WORKSPACE_OWNER)),
    db: Session = Depends(get_db),
):
    ws_id = ctx.workspace.id
    log_audit(db, "workspace.deleted", "workspace", user_id=ctx.user.id, resource_id=ws_id)
    db.delete(ctx.workspace)
    db.commit()
    return {"deleted": True, "workspace_id": ws_id}
