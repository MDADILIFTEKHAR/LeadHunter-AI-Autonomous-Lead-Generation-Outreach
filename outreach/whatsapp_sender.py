import httpx
import time
from config import config
from database import get_connection, save_lead
from models import Lead, LeadStatus
from utils.logger import logger
from utils.error_handler import error_handler
from datetime import datetime
from outreach.rate_limiter import limiter

def verify_demo_url(url: str) -> bool:
    if not url:
        return False
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(url)
            return response.status_code == 200
    except Exception:
        return False

def send_whatsapp():
    """
    Sends WhatsApp messages to APPROVED leads via Meta API.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE status = 'APPROVED'")
        rows = cursor.fetchall()

    processed_count = 0
    for row in rows:
        lead = Lead(
            lead_id=row[0], business_name=row[1], category=row[2], city=row[3], phone=row[4],
            address=row[5], website_url=row[6], website_status=row[7], email=row[8],
            instagram=row[9], facebook=row[10], lead_score=row[11], lead_tier=row[12],
            qualification_reason=row[13], demo_url=row[14], demo_status=row[15],
            email_message=row[16], whatsapp_message=row[17], approval_status=row[18],
            email_status=row[19], whatsapp_status=row[20], source_url=row[21],
            raw_data=row[22], status=LeadStatus(row[23]), created_at=row[24],
            updated_at=row[25], error_log=row[26], quality_score=row[27]
        )

        if not lead.phone or lead.whatsapp_status == "SENT" or lead.whatsapp_status == "DRY_RUN_SENT":
            continue

        if not verify_demo_url(lead.demo_url):
            logger.warning(f"Demo URL failed for {lead.business_name}. Skipping WhatsApp.")
            continue

        if not limiter.can_send_whatsapp():
            logger.error("WhatsApp rate limit reached. Stopping batch.")
            break

        if config.DRY_RUN:
            logger.info(f"DRY RUN — would send WhatsApp to {lead.business_name}: {lead.whatsapp_message[:50]}...")
            lead.whatsapp_status = "DRY_RUN_SENT"
            save_lead(lead)
            processed_count += 1
            continue

        import re
        digits = re.sub(r'\D', '', lead.phone)
        if digits.startswith('91') and len(digits) > 10:
            formatted_phone = f"+{digits}"
        elif len(digits) == 10:
            formatted_phone = f"+91{digits}"
        else:
            logger.warning(f"Invalid phone for WhatsApp: {lead.phone}")
            continue

        def do_send():
            url = f"https://graph.facebook.com/v17.0/{config.WHATSAPP_PHONE_ID}/messages"
            headers = {"Authorization": f"Bearer {config.WHATSAPP_TOKEN}", "Content-Type": "application/json"}
            payload = {
                "messaging_product": "whatsapp",
                "to": formatted_phone,
                "type": "text",
                "text": {"body": lead.whatsapp_message}
            }
            with httpx.Client() as client:
                response = client.post(url, headers=headers, json=payload)
                if response.status_code != 200:
                    raise Exception(f"WhatsApp API Error {response.status_code}: {response.text}")
                return True

        try:
            if error_handler.retry_with_backoff(do_send, lead.lead_id):
                lead.whatsapp_status = "SENT"
                lead.status = LeadStatus.SENT
                lead.last_contacted_at = datetime.now().isoformat()
                limiter.mark_whatsapp_sent()
                logger.info(f"WhatsApp successfully sent to {lead.business_name}")
        except Exception as e:
            logger.error(f"Exception sending WhatsApp to {lead.business_name}: {e}")
            lead.whatsapp_status = "FAILED"

        save_lead(lead)
        processed_count += 1

    return processed_count
