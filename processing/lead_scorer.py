import json
from typing import List
from models import Lead, LeadStatus
from database import save_lead, get_connection
from utils.logger import logger

WEBSITE_WEIGHTS = {
    "NO_WEBSITE": 40,
    "BROKEN_WEBSITE": 35,
    "SOCIAL_ONLY": 30,
    "DIRECTORY_ONLY": 28,
    "DOMAIN_ONLY": 20,
    "VALID_WEBSITE": 0
}

TARGET_CATEGORIES = {"restaurant", "hotel", "clinic", "salon", "gym", "shop"}

def calculate_lead_score(lead: Lead) -> tuple[int, List[str]]:
    """
    Calculates lead score based on website and business signals.
    Returns (score, reasons).
    """
    score = 0
    reasons = []

    # 1. Website signals (Value based on lack of valid website)
    ws_status = lead.website_status or "UNKNOWN"
    ws_points = WEBSITE_WEIGHTS.get(ws_status, 0)
    if ws_points > 0:
        score += ws_points
        reasons.append(f"Website {ws_status} (+{ws_points})")
    elif ws_status == "VALID_WEBSITE":
        reasons.append("Valid website found (0 pts)")

    # 2. Business signals
    # Has phone
    if lead.phone:
        score += 15
        reasons.append("Has phone (+15)")

    # Has email
    if lead.email:
        score += 10
        reasons.append("Has email (+10)")

    # Instagram
    if lead.instagram:
        score += 5
        reasons.append("Has Instagram (+5)")

    # Category match
    if lead.category and lead.category.lower() in TARGET_CATEGORIES:
        score += 10
        reasons.append(f"Target category: {lead.category} (+10)")

    # Rating and Reviews (from raw_data)
    if lead.raw_data:
        try:
            data = json.loads(lead.raw_data)
            rating = data.get("rating")
            reviews = data.get("reviews", 0)

            if isinstance(rating, (int, float)) and isinstance(reviews, int):
                if rating >= 4.0 and reviews >= 20:
                    score += 15
                    reasons.append(f"Strong presence: {rating} stars, {reviews} reviews (+15)")
                elif 3.0 <= rating < 4.0 and reviews > 0:
                    score += 8
                    reasons.append(f"Moderate presence: {rating} stars (+8)")
        except json.JSONDecodeError:
            pass

    return min(score, 100), reasons

def assign_tier(score: int) -> str:
    if score >= 70:
        return "HOT"
    elif score >= 45:
        return "WARM"
    else:
        return "LOW"

def score_and_qualify_leads():
    """
    Scores and qualifies leads with status VERIFIED.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        # Only process VERIFIED leads
        cursor.execute("SELECT * FROM leads WHERE status = 'VERIFIED'")
        rows = cursor.fetchall()

    processed_count = 0
    for row in rows:
        # Create lead object from row
        lead = Lead(
            lead_id=row[0],
            business_name=row[1],
            category=row[2],
            city=row[3],
            phone=row[4],
            address=row[5],
            website_url=row[6],
            website_status=row[7],
            email=row[8],
            instagram=row[9],
            facebook=row[10],
            lead_score=row[11],
            lead_tier=row[12],
            qualification_reason=row[13],
            demo_url=row[14],
            demo_status=row[15],
            email_message=row[16],
            whatsapp_message=row[17],
            approval_status=row[18],
            email_status=row[19],
            whatsapp_status=row[20],
            source_url=row[21],
            raw_data=row[22],
            status=LeadStatus(row[23]),
            created_at=row[24],
            updated_at=row[25],
            error_log=row[26],
            quality_score=row[27]
        )

        score, reasons = calculate_lead_score(lead)
        tier = assign_tier(score)

        lead.lead_score = score
        lead.lead_tier = tier
        lead.qualification_reason = "; ".join(reasons)

        # Qualification Logic
        if tier in ("HOT", "WARM"):
            lead.status = LeadStatus.QUALIFIED
            logger.info(f"Qualified lead: {lead.business_name} as {tier} (Score: {score})")
        else:
            logger.info(f"Lead {lead.business_name} marked as LOW priority (Score: {score})")

        save_lead(lead)
        processed_count += 1

    logger.info(f"Completed scoring and qualification for {processed_count} leads.")
    return processed_count
