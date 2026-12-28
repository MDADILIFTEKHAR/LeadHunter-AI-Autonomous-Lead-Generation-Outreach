from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from backend.db.models import DEFAULT_SCORING_WEIGHTS, Lead, LeadAnalysis, LeadScore, Workspace

TARGET_CATEGORIES = {
    "restaurant", "cafe", "hotel", "clinic", "dental", "dentist",
    "salon", "spa", "gym", "fitness", "shop", "store", "agency", "hospital",
}


def assign_tier(score: int) -> str:
    if score >= 80:
        return "HOT"
    if score >= 50:
        return "WARM"
    return "COLD"


def compute_explainable_score(
    lead: Lead,
    weights: Optional[Dict[str, int]] = None,
    latest_analysis: Optional[LeadAnalysis] = None,
) -> Tuple[int, str, Dict[str, Any], str, str]:
    """
    Computes an explainable 0-100 score using workspace-configurable weights.
    Categories: HOT (80-100), WARM (50-79), COLD (0-49).
    """
    w = dict(DEFAULT_SCORING_WEIGHTS)
    if weights:
        for k, v in weights.items():
            if k in w and isinstance(v, (int, float)) and v >= 0:
                w[k] = v

    weight_sum = sum(w.values()) or 100

    # Raw factor ratios in [0.0, 1.0]
    fit_ratio = 0.2
    if lead.rating is not None and lead.rating >= 4.0:
        fit_ratio += 0.4
    elif lead.rating is not None and lead.rating >= 3.0:
        fit_ratio += 0.2
    if lead.review_count is not None and lead.review_count >= 25:
        fit_ratio += 0.4
    elif lead.review_count is not None and lead.review_count >= 5:
        fit_ratio += 0.2
    fit_ratio = min(fit_ratio, 1.0)

    ws_status = (lead.website_status or "unknown").lower()
    if ws_status in ("no_website", "broken_website"):
        web_ratio = 1.0
    elif ws_status in ("social_only", "directory_only"):
        web_ratio = 0.85
    elif ws_status == "valid_website":
        # Check verified audit weaknesses if available
        if latest_analysis and latest_analysis.verified_signals:
            sig = latest_analysis.verified_signals
            issues = 0
            if not sig.get("uses_https"):
                issues += 1
            if not sig.get("has_viewport_meta"):
                issues += 1
            if not sig.get("has_meta_description"):
                issues += 1
            web_ratio = min(0.2 + issues * 0.25, 0.9)
        else:
            web_ratio = 0.25
    else:
        web_ratio = 0.5

    opp_count = len(latest_analysis.opportunities) if latest_analysis else (
        2 if ws_status in ("no_website", "broken_website", "social_only") else 1
    )
    opp_ratio = min(opp_count / 3.0, 1.0)

    contact_ratio = 0.0
    if lead.email:
        contact_ratio += 0.45
    if lead.phone:
        contact_ratio += 0.35
    if lead.instagram_url or lead.facebook_url or lead.linkedin_url:
        contact_ratio += 0.20
    contact_ratio = min(contact_ratio, 1.0)

    cat_lower = (lead.category or "").lower()
    ind_lower = (lead.industry or "").lower()
    ind_ratio = 1.0 if any(t in cat_lower or t in ind_lower for t in TARGET_CATEGORIES) else 0.5

    eng_ratio = 0.2
    if lead.status in ("interested", "meeting_scheduled", "converted"):
        eng_ratio = 1.0
    elif lead.status == "contacted":
        eng_ratio = 0.6
    elif lead.status == "qualified":
        eng_ratio = 0.4

    raw_ratios = {
        "business_fit": fit_ratio,
        "website_quality": web_ratio,
        "opportunities": opp_ratio,
        "contact_info": contact_ratio,
        "industry_relevance": ind_ratio,
        "engagement_history": eng_ratio,
    }

    factors: Dict[str, Any] = {}
    reasons: List[str] = []
    weighted_total = 0.0

    for key, ratio in raw_ratios.items():
        max_pts = (w[key] / weight_sum) * 100.0
        pts = round(ratio * max_pts, 1)
        weighted_total += pts
        factors[key] = {
            "score": pts,
            "max": round(max_pts, 1),
            "ratio": round(ratio, 2),
        }
        reasons.append(f"{key.replace('_', ' ').title()}: {pts}/{round(max_pts, 1)}")

    total_score = max(0, min(100, int(round(weighted_total))))
    tier = assign_tier(total_score)

    if tier == "HOT":
        next_action = "Generate personalized outreach draft and queue for immediate human approval."
    elif tier == "WARM":
        next_action = "Enrich contact details, review website findings, and schedule campaign outreach."
    else:
        next_action = "Keep in nurture pool or verify business website/contact details before outreach."

    summary = f"Tier {tier} ({total_score}/100) — " + "; ".join(reasons)
    return total_score, tier, factors, summary, next_action


def score_and_persist_lead(db: Session, workspace: Workspace, lead: Lead) -> LeadScore:
    latest_analysis = (
        db.query(LeadAnalysis)
        .filter(LeadAnalysis.lead_id == lead.id, LeadAnalysis.workspace_id == workspace.id)
        .order_by(LeadAnalysis.created_at.desc())
        .first()
    )
    total, tier, factors, summary, next_action = compute_explainable_score(
        lead, weights=workspace.scoring_weights, latest_analysis=latest_analysis
    )
    lead.lead_score = total
    lead.lead_tier = tier
    if lead.status == "new" and tier in ("HOT", "WARM"):
        lead.status = "qualified"

    score_row = LeadScore(
        workspace_id=workspace.id,
        lead_id=lead.id,
        total_score=total,
        tier=tier,
        factors=factors,
        weights_used=workspace.scoring_weights or DEFAULT_SCORING_WEIGHTS,
        reason_summary=summary,
        suggested_next_action=next_action,
    )
    db.add(score_row)
    return score_row
