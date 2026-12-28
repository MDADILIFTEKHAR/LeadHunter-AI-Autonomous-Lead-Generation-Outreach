import smtplib
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from config import config
from database import get_connection, save_lead
from models import Lead, LeadStatus
from utils.logger import logger
from utils.error_handler import error_handler
from datetime import datetime
from outreach.rate_limiter import limiter
import httpx

def verify_demo_url(url: str) -> bool:
    if not url:
        return False
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(url)
            return response.status_code == 200
    except Exception:
        return False

def send_emails():
    """
    Sends emails to APPROVED leads.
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

        if not lead.email or lead.email_status == "SENT" or lead.email_status == "DRY_RUN_SENT":
            continue

        if not verify_demo_url(lead.demo_url):
            logger.warning(f"Demo URL failed for {lead.business_name}. Skipping email.")
            continue

        if not limiter.can_send_email():
            logger.error("Email rate limit reached. Stopping batch.")
            break

        if config.DRY_RUN:
            logger.info(f"DRY RUN — would send email to {lead.business_name}: {lead.email_message[:50]}...")
            lead.email_status = "DRY_RUN_SENT"
            save_lead(lead)
            processed_count += 1
            continue

        def do_send():
            msg = MIMEMultipart()
            msg['From'] = config.SENDER_EMAIL
            msg['To'] = lead.email
            parts = lead.email_message.split("\n\n", 1)
            subject = parts[0].replace("Subject: ", "").strip() if len(parts) > 0 else "Special Offer"
            body = parts[1].strip() if len(parts) > 1 else lead.email_message
            msg['Subject'] = subject
            msg.attach(MIMEText(body, 'plain'))
            with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
                server.login(config.SENDER_EMAIL, config.GMAIL_APP_PASSWORD)
                server.send_message(msg)
            return True

        try:
            if error_handler.retry_with_backoff(do_send, lead.lead_id):
                lead.email_status = "SENT"
                lead.status = LeadStatus.SENT
                lead.last_contacted_at = datetime.now().isoformat()
                limiter.mark_email_sent()
                logger.info(f"Email successfully sent to {lead.business_name}")
        except Exception as e:
            logger.error(f"Failed to send email to {lead.business_name}: {e}")
            lead.email_status = "FAILED"
            lead.error_log = f"Email error: {str(e)}"

        save_lead(lead)
        processed_count += 1
        time.sleep(3)

    return processed_count
