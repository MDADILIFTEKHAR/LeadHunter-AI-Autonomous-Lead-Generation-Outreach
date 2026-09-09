import json
from typing import List
from models import Lead, LeadStatus
from database import save_lead, get_lead, get_connection
from processing.normalize import normalize_business_name, normalize_phone, normalize_website, normalize_address
from utils.logger import logger

def calculate_quality_score(lead: Lead) -> int:
    score = 0
    # Phone: +20
    if lead.phone and len(normalize_phone(lead.phone)) == 10:
        score += 20
    # Website: +20
    if lead.website_url:
        score += 20
    # Address: +20
    if lead.address:
        score += 20
    # Rating and Reviews from raw_data
    if lead.raw_data:
        try:
            data = json.loads(lead.raw_data)
            # Rating: +10
            if data.get("rating"):
                score += 10
            # 10+ reviews: +15
            reviews = data.get("reviews", 0)
            if isinstance(reviews, int) and reviews >= 10:
                score += 15
        except json.JSONDecodeError:
            pass
    # Email: +15
    if lead.email:
        score += 15

    return min(score, 100)

def deduplicate_leads(leads: List[Lead]):
    """
    Compares provided leads against the database and marks duplicates.
    """
    processed_leads = []

    for lead in leads:
        # 1. Update Quality Score first
        lead.quality_score = calculate_quality_score(lead)

        # 2. Deduplication Logic
        is_duplicate = False
        dupe_reason = ""

        # Normalize current lead data for comparison
        norm_name = normalize_business_name(lead.business_name)
        norm_phone = normalize_phone(lead.phone)
        norm_web = normalize_website(lead.website_url)
        norm_addr = normalize_address(lead.address)

        # Fetch all leads to compare (in a real app, we'd query the DB for candidates)
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT lead_id, business_name, phone, website_url, address FROM leads")
            existing_leads = cursor.fetchall()

            for ex_id, ex_name, ex_phone, ex_web, ex_addr in existing_leads:
                if ex_id == lead.lead_id:
                    continue # Skip self

                # Normalized comparison
                ex_norm_name = normalize_business_name(ex_name)
                ex_norm_phone = normalize_phone(ex_phone)
                ex_norm_web = normalize_website(ex_web)
                ex_norm_addr = normalize_address(ex_addr)

                # "Does NOT merge different branches (same name, different address = keep both)"
                # So we only consider it a duplicate if the address matches.
                if norm_addr and ex_norm_addr and norm_addr == ex_norm_addr:
                    if norm_name == ex_norm_name:
                        is_duplicate = True
                        dupe_reason = f"Same name and address as {ex_id}"
                        break
                    if norm_phone and ex_norm_phone and norm_phone == ex_norm_phone:
                        is_duplicate = True
                        dupe_reason = f"Same phone and address as {ex_id}"
                        break
                    if norm_web and ex_norm_web and norm_web == ex_norm_web:
                        is_duplicate = True
                        dupe_reason = f"Same website and address as {ex_id}"
                        break

        if is_duplicate:
            lead.status = LeadStatus.DUPLICATE
            logger.info(f"Duplicate detected: {lead.business_name}. Reason: {dupe_reason}")

        # Save final state (including status and quality score)
        save_lead(lead)
        processed_leads.append(lead)

    return processed_leads
