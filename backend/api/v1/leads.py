from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session

from backend.db.models import (
    Activity,
    Lead,
    LeadAnalysis,
    LeadContact,
    LeadNote,
    LeadScore,
    LeadStatusEnum,
    OutreachMessage,
)
from backend.db.session import get_db
from backend.deps.auth import WorkspaceContext, get_workspace_context
from backend.services.audit import log_activity, log_audit
from backend.services.export import leads_to_csv, leads_to_xlsx_bytes
from backend.services.scoring import score_and_persist_lead
from backend.services.website_audit import classify_website_url
from processing.normalize import normalize_business_name, normalize_phone

router = APIRouter(prefix="/leads", tags=["Leads & CRM"])


class CreateLeadRequest(BaseModel):
    business_name: str = Field(min_length=1, max_length=255)
    category: str = Field(default="General", max_length=120)
    industry: str = Field(default="", max_length=120)
    country: str = Field(default="India", max_length=100)
    state: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=120)
    address: str = Field(default="", max_length=500)
    phone: str = Field(default="", max_length=64)
    email: Optional[str] = Field(default=None, max_length=255)
    website_url: Optional[str] = Field(default=None, max_length=500)
    rating: Optional[float] = Field(default=None, ge=0, le=5)
    review_count: Optional[int] = Field(default=None, ge=0)
    tags: List[str] = Field(default_factory=list)
    custom_fields: dict = Field(default_factory=dict)


class UpdateLeadRequest(BaseModel):
    business_name: Optional[str] = Field(default=None, max_length=255)
    category: Optional[str] = Field(default=None, max_length=120)
    industry: Optional[str] = Field(default=None, max_length=120)
    city: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=500)
    phone: Optional[str] = Field(default=None, max_length=64)
    email: Optional[str] = Field(default=None, max_length=255)
    website_url: Optional[str] = Field(default=None, max_length=500)
    status: Optional[LeadStatusEnum] = None
    owner_id: Optional[str] = None
    tags: Optional[List[str]] = None
    custom_fields: Optional[dict] = None


class CreateNoteRequest(BaseModel):
    content: str = Field(min_length=1, max_length=3000)


class CreateContactRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    title: str = Field(default="", max_length=120)
    email: Optional[str] = None
    phone: Optional[str] = None
    is_primary: bool = False
    whatsapp_opted_in: bool = False
    email_opted_in: bool = True


class BulkActionRequest(BaseModel):
    lead_ids: List[str] = Field(min_length=1)
    action: str = Field(pattern="^(update_status|add_tag|delete)$")
    status: Optional[LeadStatusEnum] = None
    tag: Optional[str] = None


def _serialize_lead(l: Lead) -> dict:
    return {
        "id": l.id,
        "workspace_id": l.workspace_id,
        "owner_id": l.owner_id,
        "business_name": l.business_name,
        "category": l.category,
        "industry": l.industry,
        "country": l.country,
        "state": l.state,
        "city": l.city,
        "address": l.address,
        "phone": l.phone,
        "email": l.email,
        "website_url": l.website_url,
        "website_status": l.website_status,
        "company_size": l.company_size,
        "rating": l.rating,
        "review_count": l.review_count,
        "instagram_url": l.instagram_url,
        "facebook_url": l.facebook_url,
        "linkedin_url": l.linkedin_url,
        "google_maps_url": l.google_maps_url,
        "source": l.source,
        "status": l.status,
        "lead_score": l.lead_score,
        "lead_tier": l.lead_tier,
        "tags": l.tags or [],
        "custom_fields": l.custom_fields or {},
        "last_contacted_at": l.last_contacted_at.isoformat() if l.last_contacted_at else None,
        "created_at": l.created_at.isoformat() if l.created_at else None,
        "updated_at": l.updated_at.isoformat() if l.updated_at else None,
    }


def _get_lead_or_404(db: Session, workspace_id: str, lead_id: str) -> Lead:
    lead = (
        db.query(Lead)
        .filter(Lead.id == lead_id, Lead.workspace_id == workspace_id)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    return lead


@router.get("")
def list_leads(
    search: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    tier: Optional[str] = None,
    city: Optional[str] = None,
    category: Optional[str] = None,
    has_website: Optional[bool] = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    q = db.query(Lead).filter(Lead.workspace_id == ctx.workspace.id)

    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Lead.business_name.ilike(term),
                Lead.city.ilike(term),
                Lead.category.ilike(term),
                Lead.email.ilike(term),
                Lead.phone.ilike(term),
            )
        )
    if status_filter:
        q = q.filter(Lead.status == status_filter)
    if tier:
        q = q.filter(Lead.lead_tier == tier.upper())
    if city:
        q = q.filter(Lead.city.ilike(f"%{city.strip()}%"))
    if category:
        q = q.filter(Lead.category.ilike(f"%{category.strip()}%"))
    if has_website is True:
        q = q.filter(Lead.website_url.isnot(None), Lead.website_url != "")
    elif has_website is False:
        q = q.filter(or_(Lead.website_url.is_(None), Lead.website_url == ""))

    sort_col_map = {
        "created_at": Lead.created_at,
        "lead_score": Lead.lead_score,
        "business_name": Lead.business_name,
        "rating": Lead.rating,
    }
    col = sort_col_map.get(sort_by, Lead.created_at)
    q = q.order_by(asc(col) if sort_dir.lower() == "asc" else desc(col))

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [_serialize_lead(l) for l in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


@router.get("/export")
def export_leads(
    fmt: str = Query(default="csv", alias="format", pattern="^(csv|xlsx)$"),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    leads = (
        db.query(Lead)
        .filter(Lead.workspace_id == ctx.workspace.id)
        .order_by(Lead.created_at.desc())
        .all()
    )
    log_audit(
        db, "leads.export", "lead",
        workspace_id=ctx.workspace.id, user_id=ctx.user.id,
        details={"format": fmt, "count": len(leads)},
    )
    db.commit()

    if fmt == "xlsx":
        data, media_type = leads_to_xlsx_bytes(leads)
        ext = "xlsx" if "spreadsheetml" in media_type else "csv"
        return Response(
            content=data,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="leadhunter-leads.{ext}"'},
        )
    return Response(
        content=leads_to_csv(leads),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="leadhunter-leads.csv"'},
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_lead(
    payload: CreateLeadRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = Lead(
        workspace_id=ctx.workspace.id,
        owner_id=ctx.user.id,
        business_name=payload.business_name.strip(),
        normalized_name=normalize_business_name(payload.business_name),
        category=payload.category.strip(),
        industry=(payload.industry or payload.category).strip(),
        country=payload.country.strip(),
        state=payload.state.strip(),
        city=payload.city.strip(),
        address=payload.address.strip(),
        phone=payload.phone.strip(),
        normalized_phone=normalize_phone(payload.phone),
        email=payload.email.strip().lower() if payload.email else None,
        website_url=payload.website_url.strip() if payload.website_url else None,
        website_status=classify_website_url(payload.website_url),
        rating=payload.rating,
        review_count=payload.review_count,
        tags=payload.tags,
        custom_fields=payload.custom_fields,
        source="manual",
        status=LeadStatusEnum.NEW.value,
    )
    db.add(lead)
    db.flush()
    score_and_persist_lead(db, ctx.workspace, lead)
    log_activity(
        db, ctx.workspace.id, "lead_created",
        f"Lead '{lead.business_name}' added manually.",
        lead_id=lead.id, actor_id=ctx.user.id,
    )
    db.commit()
    db.refresh(lead)
    return _serialize_lead(lead)


@router.post("/bulk-action")
def bulk_action(
    payload: BulkActionRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    leads = (
        db.query(Lead)
        .filter(Lead.workspace_id == ctx.workspace.id, Lead.id.in_(payload.lead_ids))
        .all()
    )
    affected = 0
    for lead in leads:
        if payload.action == "update_status" and payload.status:
            lead.status = payload.status.value
            affected += 1
        elif payload.action == "add_tag" and payload.tag:
            tags = list(lead.tags or [])
            if payload.tag not in tags:
                tags.append(payload.tag.strip())
                lead.tags = tags
            affected += 1
        elif payload.action == "delete":
            db.delete(lead)
            affected += 1

    log_audit(
        db, f"leads.bulk_{payload.action}", "lead",
        workspace_id=ctx.workspace.id, user_id=ctx.user.id,
        details={"affected": affected},
    )
    db.commit()
    return {"affected": affected, "action": payload.action}


@router.get("/{lead_id}")
def get_lead_detail(
    lead_id: str,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = _get_lead_or_404(db, ctx.workspace.id, lead_id)
    notes = db.query(LeadNote).filter(LeadNote.lead_id == lead.id).order_by(LeadNote.created_at.desc()).all()
    contacts = db.query(LeadContact).filter(LeadContact.lead_id == lead.id).all()
    activities = db.query(Activity).filter(Activity.lead_id == lead.id).order_by(Activity.created_at.desc()).limit(50).all()
    analysis = db.query(LeadAnalysis).filter(LeadAnalysis.lead_id == lead.id).order_by(LeadAnalysis.created_at.desc()).first()
    score = db.query(LeadScore).filter(LeadScore.lead_id == lead.id).order_by(LeadScore.created_at.desc()).first()
    messages = db.query(OutreachMessage).filter(OutreachMessage.lead_id == lead.id).order_by(OutreachMessage.created_at.desc()).all()

    data = _serialize_lead(lead)
    data["notes"] = [
        {"id": n.id, "content": n.content, "author_id": n.author_id, "created_at": n.created_at.isoformat()}
        for n in notes
    ]
    data["contacts"] = [
        {
            "id": c.id, "full_name": c.full_name, "title": c.title,
            "email": c.email, "phone": c.phone, "is_primary": c.is_primary,
            "whatsapp_opted_in": c.whatsapp_opted_in, "email_opted_in": c.email_opted_in,
        }
        for c in contacts
    ]
    data["activities"] = [
        {"id": a.id, "activity_type": a.activity_type, "description": a.description, "created_at": a.created_at.isoformat()}
        for a in activities
    ]
    data["latest_analysis"] = (
        {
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
            "created_at": analysis.created_at.isoformat(),
        }
        if analysis else None
    )
    data["latest_score"] = (
        {
            "id": score.id,
            "total_score": score.total_score,
            "tier": score.tier,
            "factors": score.factors,
            "reason_summary": score.reason_summary,
            "suggested_next_action": score.suggested_next_action,
            "created_at": score.created_at.isoformat(),
        }
        if score else None
    )
    data["messages"] = [
        {
            "id": m.id, "channel": m.channel, "direction": m.direction,
            "subject": m.subject, "body": m.body,
            "approval_status": m.approval_status, "delivery_status": m.delivery_status,
            "sent_at": m.sent_at.isoformat() if m.sent_at else None,
            "created_at": m.created_at.isoformat(),
        }
        for m in messages
    ]
    return data


@router.patch("/{lead_id}")
def update_lead(
    lead_id: str,
    payload: UpdateLeadRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = _get_lead_or_404(db, ctx.workspace.id, lead_id)
    changes = []
    for field in ("business_name", "category", "industry", "city", "address", "phone", "email", "website_url", "owner_id", "tags", "custom_fields"):
        val = getattr(payload, field)
        if val is not None:
            setattr(lead, field, val)
            changes.append(field)
    if payload.business_name is not None:
        lead.normalized_name = normalize_business_name(payload.business_name)
    if payload.phone is not None:
        lead.normalized_phone = normalize_phone(payload.phone)
    if payload.website_url is not None:
        lead.website_status = classify_website_url(payload.website_url)
    if payload.status is not None:
        old_status = lead.status
        lead.status = payload.status.value
        log_activity(
            db, ctx.workspace.id, "status_changed",
            f"Status changed from {old_status} to {lead.status}.",
            lead_id=lead.id, actor_id=ctx.user.id,
        )

    if changes:
        log_activity(
            db, ctx.workspace.id, "lead_updated",
            f"Updated fields: {', '.join(changes)}.",
            lead_id=lead.id, actor_id=ctx.user.id,
        )
    db.commit()
    db.refresh(lead)
    return _serialize_lead(lead)


@router.delete("/{lead_id}")
def delete_lead(
    lead_id: str,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = _get_lead_or_404(db, ctx.workspace.id, lead_id)
    name = lead.business_name
    db.delete(lead)
    log_audit(
        db, "lead.deleted", "lead",
        workspace_id=ctx.workspace.id, user_id=ctx.user.id, resource_id=lead_id,
        details={"business_name": name},
    )
    db.commit()
    return {"deleted": True, "id": lead_id}


@router.post("/{lead_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(
    lead_id: str,
    payload: CreateNoteRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = _get_lead_or_404(db, ctx.workspace.id, lead_id)
    note = LeadNote(
        workspace_id=ctx.workspace.id,
        lead_id=lead.id,
        author_id=ctx.user.id,
        content=payload.content.strip(),
    )
    db.add(note)
    log_activity(db, ctx.workspace.id, "note_added", "Added an internal note.", lead_id=lead.id, actor_id=ctx.user.id)
    db.commit()
    db.refresh(note)
    return {"id": note.id, "content": note.content, "created_at": note.created_at.isoformat()}


@router.post("/{lead_id}/contacts", status_code=status.HTTP_201_CREATED)
def add_contact(
    lead_id: str,
    payload: CreateContactRequest,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: Session = Depends(get_db),
):
    lead = _get_lead_or_404(db, ctx.workspace.id, lead_id)
    contact = LeadContact(
        workspace_id=ctx.workspace.id,
        lead_id=lead.id,
        full_name=payload.full_name.strip(),
        title=payload.title.strip(),
        email=payload.email.strip().lower() if payload.email else None,
        phone=payload.phone.strip() if payload.phone else None,
        is_primary=payload.is_primary,
        whatsapp_opted_in=payload.whatsapp_opted_in,
        email_opted_in=payload.email_opted_in,
    )
    db.add(contact)
    log_activity(db, ctx.workspace.id, "contact_added", f"Added contact '{contact.full_name}'.", lead_id=lead.id, actor_id=ctx.user.id)
    db.commit()
    db.refresh(contact)
    return {"id": contact.id, "full_name": contact.full_name, "email": contact.email, "phone": contact.phone}
