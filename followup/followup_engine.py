import time
from datetime import datetime, timedelta
from config import config
from database import get_connection, save_lead
from models import Lead, LeadStatus
from ai.personalizer import generate_followup_message
from utils.logger import logger
from approval.approval_queue import move_to_approval_queue, add_to_approval_queue

def get_days_since(date_str):
    if not date_str:
        return None
    last_date = datetime.fromisoformat(date_str)
    delta = datetime.now() - last_date
    return delta.days

def process_followups():
    """
    Identifies leads due for follow-up, generates messages, and moves them to approval.
    """
    print("\nChecking for leads due for follow-up...")

    with get_connection() as conn:
        cursor = conn.cursor()
        # Only follow up with leads that were SENT (Initial outreach done)
        # And not already in a terminal state like REPLIED, CONVERTED, etc.
        cursor.execute("SELECT * FROM leads WHERE status = 'SENT'")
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
            updated_at=row[25], error_log=row[26], quality_score=row[27],
            followup_count=row[28] if len(row) > 28 else 0,
            last_contacted_at=row[29] if len(row) > 29 else None
        )

        # Stop if lead status changed in DB but not yet in this loop
        if lead.status in (LeadStatus.REPLIED, LeadStatus.DO_NOT_CONTACT, LeadStatus.CONVERTED):
            continue

        days_since = get_days_since(lead.last_contacted_at)
        if days_since is None:
            # If it was SENT but never marked as contacted, we treat it as Day 0
            continue

        next_followup_num = lead.followup_count + 1

        # Check if we hit max follow-ups
        if next_followup_num > config.MAX_FOLLOWUPS:
            if days_since >= config.FOLLOWUP_STOP_DAY:
                logger.info(f"Lead {lead.business_name} reached stop day. Marking as COLD.")
                lead.status = LeadStatus.COLD
                save_lead(lead)
            continue

        # Check schedule
        required_days = config.FOLLOWUP_SCHEDULE.get(next_followup_num)
        if required_days and days_since >= required_days:
            print(f"Processing follow-up {next_followup_num} for {lead.business_name} (Days since: {days_since})")

            # Generate follow-up message
            followup_msg = generate_followup_message(lead, next_followup_num)

            if followup_msg:
                # Update lead and move to approval
                lead.whatsapp_message = followup_msg
                lead.followup_count = next_followup_num
                # We don't update last_contacted_at yet; that happens when the message is actually SENT

                # add_to_approval_queue expects a Lead object
                add_to_approval_queue(lead)
                processed_count += 1
                logger.info(f"Follow-up {next_followup_num} generated and queued for {lead.business_name}")
            else:
                logger.warning(f"Failed to generate follow-up {next_followup_num} for {lead.business_name}")

    print(f"Queued {processed_count} follow-ups for approval.")
    return processed_count
