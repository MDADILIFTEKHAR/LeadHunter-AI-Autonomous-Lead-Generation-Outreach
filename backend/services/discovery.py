import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

from sqlalchemy.orm import Session

from backend.config import settings
from backend.db.models import DiscoveryJob, Lead, Workspace
from backend.services.audit import log_activity, create_notification
from backend.services.scoring import score_and_persist_lead
from backend.services.website_audit import classify_website_url
from processing.normalize import normalize_business_name, normalize_phone


def _make_slug(name: str, city: str) -> str:
    combined = f"{name} {city}".lower()
    combined = re.sub(r"[^a-z0-9\s]", "", combined)
    return re.sub(r"\s+", "-", combined).strip("-")[:200]


def run_serpapi_discovery(
    db: Session,
    workspace: Workspace,
    user_id: Optional[str],
    category: str,
    location: str,
    country: str = "India",
    state: str = "",
    max_results: int = 10,
    website_filter: str = "any",  # any | with_website | without_website
    api_key_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Runs a tracked lead discovery job via SerpAPI Google Maps engine.
    Never fabricates businesses, emails, or phone numbers.
    """
    job = DiscoveryJob(
        workspace_id=workspace.id,
        created_by=user_id,
        provider="serpapi",
        query_params={
            "category": category,
            "location": location,
            "country": country,
            "state": state,
            "max_results": max_results,
            "website_filter": website_filter,
        },
        status="running",
    )
    db.add(job)
    db.flush()

    api_key = api_key_override or settings.SERPAPI_KEY
    if not api_key:
        job.status = "failed"
        job.error_message = "SERPAPI_KEY is not configured. Configure it in Integrations or .env."
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return {"job": job, "leads": []}

    try:
        from serpapi import GoogleSearch

        query = f"{category} in {location}".strip()
        if state and state.lower() not in location.lower():
            query = f"{query}, {state}"
        if country and country.lower() not in query.lower():
            query = f"{query}, {country}"

        search = GoogleSearch({
            "engine": "google_maps",
            "q": query,
            "type": "search",
            "api_key": api_key,
            "num": min(max_results, settings.MAX_LEADS_PER_SEARCH),
        })
        results = search.get_dict()
        if "error" in results:
            raise RuntimeError(str(results["error"]))

        raw_items = results.get("local_results", []) or []
        job.found_count = len(raw_items)
        saved_leads: List[Lead] = []
        dupes = 0

        for item in raw_items[:max_results]:
            name = (item.get("title") or "").strip()
            if not name:
                continue
            website = item.get("website")
            if website_filter == "with_website" and not website:
                continue
            if website_filter == "without_website" and website:
                continue

            phone = (item.get("phone") or "").strip()
            address = (item.get("address") or "").strip()
            norm_name = normalize_business_name(name)
            norm_phone = normalize_phone(phone)

            # Deduplicate within workspace
            existing = (
                db.query(Lead)
                .filter(
                    Lead.workspace_id == workspace.id,
                    Lead.normalized_name == norm_name,
                    Lead.city == location,
                )
                .first()
            )
            if not existing and norm_phone:
                existing = (
                    db.query(Lead)
                    .filter(
                        Lead.workspace_id == workspace.id,
                        Lead.normalized_phone == norm_phone,
                    )
                    .first()
                )
            if existing:
                dupes += 1
                continue

            lead = Lead(
                workspace_id=workspace.id,
                owner_id=user_id,
                business_name=name,
                normalized_name=norm_name,
                category=(item.get("category") or category).strip(),
                industry=category,
                country=country,
                state=state,
                city=location,
                address=address,
                phone=phone,
                normalized_phone=norm_phone,
                website_url=website,
                website_status=classify_website_url(website),
                rating=item.get("rating"),
                review_count=item.get("reviews"),
                google_maps_url=item.get("link") or f"https://www.google.com/maps/search/?api=1&query={quote_plus(f'{name} {address or location}')}",
                source="serpapi_google_maps",
                source_data={"place_id": item.get("place_id"), "types": item.get("types")},
                demo_slug=_make_slug(name, location),
                status="new",
            )
            db.add(lead)
            db.flush()
            score_and_persist_lead(db, workspace, lead)
            log_activity(
                db, workspace.id, "lead_discovered",
                f"Discovered via SerpAPI ({query}).",
                lead_id=lead.id, actor_id=user_id,
            )
            saved_leads.append(lead)

        job.saved_count = len(saved_leads)
        job.duplicates_removed = dupes
        job.status = "completed"
        job.completed_at = datetime.now(timezone.utc)

        create_notification(
            db, workspace.id,
            "Discovery completed",
            f"Saved {len(saved_leads)} new leads ({dupes} duplicates skipped) for '{category} in {location}'.",
            level="success",
            user_id=user_id,
        )
        db.commit()
        return {"job": job, "leads": saved_leads}
    except Exception as exc:
        job.status = "failed"
        job.error_message = str(exc)[:400]
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return {"job": job, "leads": []}
