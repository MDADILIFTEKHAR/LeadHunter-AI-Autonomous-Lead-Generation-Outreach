from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.db.models import RoleEnum, User, Workspace, WorkspaceMembership
from backend.db.session import get_db
from backend.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_RANK = {
    RoleEnum.SALES_REP.value: 1,
    RoleEnum.MANAGER.value: 2,
    RoleEnum.ADMIN.value: 3,
    RoleEnum.WORKSPACE_OWNER.value: 4,
    RoleEnum.SUPER_ADMIN.value: 5,
}


@dataclass
class WorkspaceContext:
    user: User
    workspace: Workspace
    role: str


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = payload.get("sub")
        if not user_id:
            raise ValueError("Missing subject")
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )
    return user


def get_workspace_context(
    x_workspace_id: Optional[str] = Header(default=None, alias="X-Workspace-ID"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceContext:
    if x_workspace_id:
        workspace = db.get(Workspace, x_workspace_id)
        if not workspace:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        if user.is_super_admin:
            return WorkspaceContext(user=user, workspace=workspace, role=RoleEnum.SUPER_ADMIN.value)
        membership = (
            db.query(WorkspaceMembership)
            .filter(
                WorkspaceMembership.user_id == user.id,
                WorkspaceMembership.workspace_id == workspace.id,
            )
            .first()
        )
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this workspace.",
            )
        return WorkspaceContext(user=user, workspace=workspace, role=membership.role)

    # Default to first workspace membership
    membership = (
        db.query(WorkspaceMembership)
        .filter(WorkspaceMembership.user_id == user.id)
        .order_by(WorkspaceMembership.created_at.asc())
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No workspace membership found for this user.",
        )
    workspace = db.get(Workspace, membership.workspace_id)
    return WorkspaceContext(user=user, workspace=workspace, role=membership.role)


def require_role(min_role: RoleEnum):
    min_rank = ROLE_RANK[min_role.value]

    def _checker(ctx: WorkspaceContext = Depends(get_workspace_context)) -> WorkspaceContext:
        if ROLE_RANK.get(ctx.role, 0) < min_rank:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires at least '{min_role.value}' role.",
            )
        return ctx

    return _checker
