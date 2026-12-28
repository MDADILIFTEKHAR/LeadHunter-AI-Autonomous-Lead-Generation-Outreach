import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db.models import RoleEnum, User, Workspace, WorkspaceMembership
from backend.db.session import get_db
from backend.deps.auth import get_current_user
from backend.security import (
    create_access_token,
    generate_secure_token,
    hash_password,
    verify_password,
)
from backend.services.audit import log_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "workspace"


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=160)
    workspace_name: Optional[str] = Field(default=None, max_length=160)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)


def _serialize_user(user: User, db: Session) -> dict:
    memberships = (
        db.query(WorkspaceMembership)
        .filter(WorkspaceMembership.user_id == user.id)
        .all()
    )
    workspaces = []
    for m in memberships:
        ws = db.get(Workspace, m.workspace_id)
        if ws:
            workspaces.append({
                "id": ws.id,
                "name": ws.name,
                "slug": ws.slug,
                "role": m.role,
                "timezone": ws.timezone,
            })
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_verified": user.is_verified,
        "is_super_admin": user.is_super_admin,
        "workspaces": workspaces,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please provide a valid email address.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    ws_name = (payload.workspace_name or f"{payload.full_name.split()[0]}'s Workspace").strip()
    base_slug = _slugify(ws_name)
    slug = base_slug
    counter = 1
    while db.query(Workspace).filter(Workspace.slug == slug).first():
        counter += 1
        slug = f"{base_slug}-{counter}"

    verification_token = generate_secure_token(24)
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_verified=False,
        verification_token=verification_token,
    )
    ws = Workspace(name=ws_name, slug=slug)
    db.add_all([user, ws])
    db.flush()

    membership = WorkspaceMembership(
        user_id=user.id,
        workspace_id=ws.id,
        role=RoleEnum.WORKSPACE_OWNER.value,
    )
    db.add(membership)
    log_audit(
        db, "auth.register", "user",
        workspace_id=ws.id, user_id=user.id, resource_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id, extra_claims={"email": user.email})
    response = {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user, db),
        "active_workspace_id": ws.id,
    }
    if settings.ENVIRONMENT != "production":
        response["verification_token_dev"] = verification_token
    return response


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")

    user.last_login_at = datetime.now(timezone.utc)
    membership = (
        db.query(WorkspaceMembership)
        .filter(WorkspaceMembership.user_id == user.id)
        .order_by(WorkspaceMembership.created_at.asc())
        .first()
    )
    ws_id = membership.workspace_id if membership else None
    log_audit(
        db, "auth.login", "user",
        workspace_id=ws_id, user_id=user.id, resource_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    token = create_access_token(subject=user.id, extra_claims={"email": user.email})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user, db),
        "active_workspace_id": ws_id,
    }


@router.post("/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_audit(db, "auth.logout", "user", user_id=user.id, resource_id=user.id)
    db.commit()
    return {"message": "Logged out successfully. Discard your client access token."}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_user(user, db)


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    resp = {"message": "If that account exists, a password reset link has been prepared."}
    if user:
        token = generate_secure_token(24)
        user.reset_token = token
        user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        log_audit(db, "auth.forgot_password", "user", user_id=user.id, resource_id=user.id)
        db.commit()
        if settings.ENVIRONMENT != "production":
            resp["reset_token_dev"] = token
    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.reset_token == payload.token).first()
    if not user or not user.reset_token_expires_at:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
    exp = user.reset_token_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Reset token has expired.")

    user.hashed_password = hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expires_at = None
    log_audit(db, "auth.reset_password", "user", user_id=user.id, resource_id=user.id)
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.verification_token == payload.token).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid verification token.")
    user.is_verified = True
    user.verification_token = None
    log_audit(db, "auth.verify_email", "user", user_id=user.id, resource_id=user.id)
    db.commit()
    return {"message": "Email verified successfully."}
