import httpx
import time
import json
import re
from bs4 import BeautifulSoup
from config import config
from database import get_connection, save_lead, get_lead
from models import Lead, LeadStatus
from utils.logger import logger
from utils.error_handler import error_handler
from serpapi import GoogleSearch

SOCIAL_DOMAINS = {
    "facebook.com", "instagram.com", "twitter.com", "linkedin.com",
    "zomato.com", "swiggy.com", "youtube.com", "whatsapp.com"
}

DIRECTORY_DOMAINS = {
    "justdial.com", "indiamart.com", "sulekha.com", "yellowpages.com",
    "glassdoor.com", "tripadvisor.com"
}

def classify_url(url: str) -> str:
    """
    Classifies a URL as SOCIAL_ONLY, DIRECTORY_ONLY, or potentially a VALID_WEBSITE.
    """
    if not url:
        return "NO_WEBSITE"

    url = url.lower()
    domain_match = re.search(r'https?://([^/]+)', url)
    if domain_match:
        domain = domain_match.group(1)
    else:
        domain = url.split('/')[0].split(':')[0]

    for d in SOCIAL_DOMAINS:
        if d in domain:
            return "SOCIAL_ONLY"
    for d in DIRECTORY_DOMAINS:
        if d in domain:
            return "DIRECTORY_ONLY"

    return "POTENTIAL_VALID"

def find_website_via_serpapi(lead: Lead) -> str:
    """
    Attempts to find a real website using SerpAPI search.
    """
    if not config.SERPAPI_KEY:
        return ""

    query = f"{lead.business_name} {lead.city} official website"
    params = {
        "engine": "google",
        "q": query,
        "api_key": config.SERPAPI_KEY,
        "num": 5
    }

    def call_serpapi():
        search = GoogleSearch(params)
        return search.get_dict()

    try:
        # Use error handler for API calls
        results = error_handler.retry_with_backoff(call_serpapi, lead.lead_id)
        if not results:
            return ""

        organic_results = results.get("organic_results", [])
        for res in organic_results:
            link = res.get("link")
            if link and classify_url(link) == "POTENTIAL_VALID":
                return link
    except Exception as e:
        logger.error(f"SerpAPI secondary search failed for {lead.business_name}: {e}")

    return ""

def verify_website(lead: Lead) -> str:
    """
    Verifies if a website is valid and matches the business.
    """
    url = lead.website_url

    if not url:
        url = find_website_via_serpapi(lead)
        if not url:
            return "NO_WEBSITE"

    classification = classify_url(url)
    if classification != "POTENTIAL_VALID":
        return classification

    def check_site():
        with httpx.Client(follow_redirects=True, timeout=10.0, verify=False) as client:
            response = client.get(url)
            if response.status_code != 200:
                raise Exception(f"HTTP {response.status_code}")

            content = response.text
            soup = BeautifulSoup(content, 'html.parser')
            title = soup.title.string.lower() if soup.title else ""
            body_text = soup.get_text().lower()
            biz_name_norm = lead.business_name.lower()

            if biz_name_norm in title or biz_name_norm in body_text:
                return "VALID_WEBSITE"

            if len(body_text) < 500:
                return "DOMAIN_ONLY"

            return "UNKNOWN"

    try:
        # Use error handler for network calls
        result = error_handler.retry_with_backoff(check_site, lead.lead_id)
        return result if result else "UNKNOWN"
    except Exception as e:
        logger.error(f"Error verifying website {url} for {lead.business_name}: {e}")
        return "UNKNOWN"

def process_website_verification(batch_size: int = 5):
    """
    Main loop to verify websites for leads in batches.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        # Resume capability: only process DISCOVERED or ENRICHED
        cursor.execute("SELECT * FROM leads WHERE status IN ('DISCOVERED', 'ENRICHED')")
        rows = cursor.fetchall()

    all_verified_count = 0

    for i in range(0, len(rows), batch_size):
        batch = rows[i:i + batch_size]
        logger.info(f"Processing website verification batch {i//batch_size + 1}...")

        for row in batch:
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

            status = verify_website(lead)
            lead.website_status = status
            lead.status = LeadStatus.VERIFIED

            save_lead(lead)
            all_verified_count += 1
            time.sleep(1)

    logger.info(f"Completed website verification for {all_verified_count} leads.")
    return all_verified_count
