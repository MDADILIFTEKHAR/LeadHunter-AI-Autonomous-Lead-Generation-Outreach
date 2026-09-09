import re
import httpx
import time
from config import config
from database import save_lead, get_connection
from models import Lead, LeadStatus
from utils.logger import logger

DEMO_BASE_URL = "http://127.0.0.1:8000/preview"

def generate_slug(name: str, city: str) -> str:
    """
    Generates a URL-friendly slug from business name and city.
    """
    combined = f"{name} {city}".lower()
    # Remove special characters
    combined = re.sub(r'[^a-z0-9\s]', '', combined)
    # Replace spaces with hyphens
    slug = re.sub(r'\s+', '-', combined).strip('-')
    return slug

def verify_demo_page(url: str, expected_name: str) -> bool:
    """
    Verifies that the demo page loads and contains the business name.
    """
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(url)
            if response.status_code == 200:
                # Check if business name (case insensitive) is in the HTML
                if expected_name.lower() in response.text.lower():
                    return True
    except Exception as e:
        logger.error(f"Demo verification failed for {url}: {e}")
    return False

def generate_demo_urls():
    """
    Generates unique demo URLs for PERSONALIZED leads and verifies them.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE status = 'PERSONALIZED'")
        rows = cursor.fetchall()

    processed_count = 0
    for row in rows:
        # Create lead object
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

        slug = generate_slug(lead.business_name, lead.city)
        demo_url = f"{DEMO_BASE_URL}/{slug}"

        # Verify the page is live
        if verify_demo_page(demo_url, lead.business_name):
            lead.demo_status = "READY"
            logger.info(f"Demo verified for {lead.business_name}: {demo_url}")
        else:
            lead.demo_status = "FAILED"
            logger.warning(f"Demo verification failed for {lead.business_name}")

        # Update the messages by replacing the placeholder
        if lead.email_message:
            lead.email_message = lead.email_message.replace("{{DEMO_URL}}", demo_url)
        if lead.whatsapp_message:
            lead.whatsapp_message = lead.whatsapp_message.replace("{{DEMO_URL}}", demo_url)

        lead.demo_url = demo_url
        save_lead(lead)
        processed_count += 1

    return processed_count
