import json
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db.models import Lead, LeadAnalysis, Workspace
from backend.services.website_audit import audit_website


def _strip_code_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```json"):
        t = t[7:]
    elif t.startswith("```"):
        t = t[3:]
    if t.endswith("```"):
        t = t[:-3]
    return t.strip()


def call_openrouter_chat(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    json_mode: bool = True,
) -> str:
    key = api_key or settings.OPENROUTER_API_KEY
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY is not configured.")
    chosen_model = model or settings.OPENROUTER_MODEL
    url = f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://leadhunter.ai",
        "X-Title": settings.APP_NAME,
    }
    payload: Dict[str, Any] = {
        "model": chosen_model,
        "messages": messages,
        "max_tokens": 1200,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        if resp.status_code != 200:
            raise RuntimeError(f"OpenRouter error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        return data["choices"][0]["message"]["content"]


def _build_deterministic_analysis(lead: Lead, signals: Dict[str, Any]) -> Dict[str, Any]:
    """
    Fact-based business intelligence constructed strictly from verified inputs.
    Never invents SEO rankings, speed claims, or unmeasured stats.
    """
    weaknesses: List[str] = []
    opportunities: List[str] = []
    services: List[str] = []
    evidence: List[str] = []

    ws_class = signals.get("classification", "unknown")
    if ws_class == "no_website":
        weaknesses.append("No dedicated business website listed.")
        opportunities.append("Launch a mobile-first business website to capture direct search traffic.")
        services.append("Custom Website Design & Deployment")
        evidence.append("No website URL present on lead record.")
    elif ws_class == "broken_website":
        weaknesses.append(f"Listed website failed reachability check ({signals.get('error') or signals.get('http_status')}).")
        opportunities.append("Restore or replace the unreachable website to prevent lost inquiries.")
        services.append("Website Rebuild & Reliability Audit")
        evidence.append(f"HTTP check returned status={signals.get('http_status')}, error={signals.get('error')}.")
    elif ws_class == "social_only":
        weaknesses.append("Online presence relies solely on social media links.")
        opportunities.append("Convert social traffic into bookings/leads with a dedicated landing page.")
        services.append("Conversion Landing Page & Booking Flow")
        evidence.append(f"URL classified as social_only: {signals.get('url_checked')}")
    elif ws_class == "directory_only":
        weaknesses.append("Listed URL points to a third-party directory rather than an owned domain.")
        opportunities.append("Establish brand authority with an owned domain and direct inquiry form.")
        services.append("Owned Domain Website & Local SEO Setup")
        evidence.append(f"URL classified as directory_only: {signals.get('url_checked')}")
    elif ws_class == "valid_website":
        evidence.append(
            f"Website responded HTTP {signals.get('http_status')} in {signals.get('response_time_ms')} ms."
        )
        if not signals.get("uses_https"):
            weaknesses.append("Website does not redirect to HTTPS.")
            services.append("HTTPS / SSL Hardening")
        if not signals.get("has_viewport_meta"):
            weaknesses.append("No mobile viewport meta tag detected in HTML.")
            opportunities.append("Improve mobile responsiveness with viewport configuration.")
            services.append("Responsive UX Optimization")
        if not signals.get("has_meta_description"):
            weaknesses.append("No meta description tag detected in HTML.")
            opportunities.append("Add structured meta titles/descriptions for search snippet clarity.")
            services.append("On-Page Technical SEO Basics")

    if not lead.email:
        weaknesses.append("No direct email address recorded.")
        opportunities.append("Verify a decision-maker email before email outreach.")

    if not services:
        services.append("Digital Presence & Conversion Consultation")
    if not opportunities:
        opportunities.append("Offer a concise UX and lead-capture review tailored to their category.")

    rating_note = f" Rating observed: {lead.rating}." if lead.rating is not None else ""
    overview = (
        f"{lead.business_name} is a {lead.category} business in {lead.city or 'unknown location'}."
        f"{rating_note} Website check classified presence as '{ws_class}'."
    )

    return {
        "model_used": "verified-deterministic-audit",
        "analysis_source": "verified_audit",
        "business_overview": overview,
        "weaknesses": weaknesses,
        "opportunities": opportunities,
        "recommended_services": services,
        "suggested_approach": f"Lead with the verified observation ({ws_class}) and offer one low-friction next step.",
        "outreach_strategy": "Concise personalized message referencing verified online presence findings; require human approval.",
        "confidence_score": 0.8 if ws_class in ("no_website", "valid_website", "broken_website") else 0.6,
        "evidence": evidence,
    }


def analyze_lead(
    db: Session,
    workspace: Workspace,
    lead: Lead,
    api_key_override: Optional[str] = None,
    use_ai: bool = True,
) -> LeadAnalysis:
    signals = audit_website(lead.website_url)
    lead.website_status = signals.get("classification", lead.website_status)
    if not lead.email and signals.get("emails_found"):
        lead.email = signals["emails_found"][0]

    base = _build_deterministic_analysis(lead, signals)

    key = api_key_override or settings.OPENROUTER_API_KEY
    if use_ai and key:
        prompt = (
            "Analyze this B2B lead using ONLY the verified facts below. "
            "Do NOT invent metrics, rankings, traffic, prices, or awards.\n"
            f"Business: {lead.business_name}\n"
            f"Category: {lead.category}\n"
            f"City: {lead.city}\n"
            f"Rating: {lead.rating} (Reviews: {lead.review_count})\n"
            f"Verified Website Signals: {json.dumps(signals)}\n\n"
            "Return JSON with keys: business_overview (string), weaknesses (list of strings), "
            "opportunities (list of strings), recommended_services (list of strings), "
            "suggested_approach (string), outreach_strategy (string), "
            "confidence_score (float 0-1), evidence (list of strings)."
        )
        try:
            raw = call_openrouter_chat(
                messages=[
                    {"role": "system", "content": "You are an objective B2B digital intelligence analyst. Return valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                model=workspace.default_ai_model or settings.OPENROUTER_MODEL,
                api_key=key,
                json_mode=True,
            )
            parsed = json.loads(_strip_code_fence(raw))
            if isinstance(parsed, dict) and parsed.get("business_overview"):
                base.update({
                    "model_used": workspace.default_ai_model or settings.OPENROUTER_MODEL,
                    "analysis_source": "openrouter_ai",
                    "business_overview": str(parsed.get("business_overview", base["business_overview"])),
                    "weaknesses": list(parsed.get("weaknesses", base["weaknesses"])),
                    "opportunities": list(parsed.get("opportunities", base["opportunities"])),
                    "recommended_services": list(parsed.get("recommended_services", base["recommended_services"])),
                    "suggested_approach": str(parsed.get("suggested_approach", base["suggested_approach"])),
                    "outreach_strategy": str(parsed.get("outreach_strategy", base["outreach_strategy"])),
                    "confidence_score": max(0.0, min(1.0, float(parsed.get("confidence_score", 0.7)))),
                    "evidence": list(parsed.get("evidence", base["evidence"])),
                })
        except Exception:
            # Preserve verified deterministic audit cleanly on provider failure
            base["evidence"].append("OpenRouter enrichment unavailable; showing verified audit signals.")

    analysis = LeadAnalysis(
        workspace_id=workspace.id,
        lead_id=lead.id,
        verified_signals=signals,
        **base,
    )
    if lead.status == "new":
        lead.status = "analyzed"
    db.add(analysis)
    return analysis


def generate_outreach_draft(
    workspace: Workspace,
    lead: Lead,
    analysis: Optional[LeadAnalysis],
    channel: str = "email",
    tone: str = "professional",
    language: str = "en",
    api_key_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generates a personalized outreach draft grounded in verified lead facts.
    Always returned as pending_approval — NEVER sent automatically.
    """
    findings = (
        "; ".join(analysis.weaknesses[:2]) if analysis and analysis.weaknesses
        else f"online presence status is {lead.website_status}"
    )
    services = (
        ", ".join(analysis.recommended_services[:2]) if analysis and analysis.recommended_services
        else "a tailored digital presence upgrade"
    )

    key = api_key_override or settings.OPENROUTER_API_KEY
    if key:
        prompt = (
            f"Write a concise {channel} outreach draft in language '{language}' with a '{tone}' tone.\n"
            f"Use ONLY these verified facts (never invent prices, metrics, awards, or names):\n"
            f"Business: {lead.business_name}\n"
            f"Category: {lead.category}\n"
            f"City: {lead.city}\n"
            f"Verified Findings: {findings}\n"
            f"Recommended Focus: {services}\n\n"
            "Return JSON with keys: subject (string or null for whatsapp), body (string)."
        )
        try:
            raw = call_openrouter_chat(
                messages=[
                    {"role": "system", "content": "You write crisp, respectful, non-spammy B2B outreach. Return JSON only."},
                    {"role": "user", "content": prompt},
                ],
                model=workspace.default_ai_model or settings.OPENROUTER_MODEL,
                api_key=key,
                json_mode=True,
            )
            parsed = json.loads(_strip_code_fence(raw))
            if parsed.get("body"):
                return {
                    "subject": parsed.get("subject") if channel == "email" else None,
                    "body": str(parsed["body"]),
                    "ai_model": workspace.default_ai_model or settings.OPENROUTER_MODEL,
                }
        except Exception:
            pass

    if channel == "whatsapp":
        body = (
            f"Hi {lead.business_name} team, I came across your {lead.category} listing in "
            f"{lead.city or 'your area'}. I noticed: {findings}. We help businesses with {services}. "
            f"Would you like a quick 2-minute concept preview?"
        )
        return {"subject": None, "body": body, "ai_model": "verified-template-fallback"}

    subject = f"Quick idea for {lead.business_name}'s online presence"
    body = (
        f"Hello {lead.business_name} team,\n\n"
        f"I reviewed your {lead.category} listing in {lead.city or 'your area'} and noted: {findings}.\n\n"
        f"We focus on {services} for local businesses. If you're open to it, I can share a concise "
        f"preview tailored to {lead.business_name}.\n\n"
        f"Best regards,\nLeadHunter AI Outreach Team\n\n"
        f"Reply 'unsubscribe' to opt out."
    )
    return {"subject": subject, "body": body, "ai_model": "verified-template-fallback"}
