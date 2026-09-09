import sqlite3
from database import get_connection, save_lead
from models import Lead, LeadStatus
from utils.logger import logger

def init_approval_table():
    """
    Creates the approvals table if it doesn't exist.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS approvals (
                approval_id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id TEXT NOT NULL,
                business_name TEXT,
                lead_score INTEGER,
                lead_tier TEXT,
                email_message TEXT,
                whatsapp_message TEXT,
                demo_url TEXT,
                website_status TEXT,
                approval_status TEXT DEFAULT 'PENDING_APPROVAL',
                reviewed_at TEXT,
                notes TEXT,
                FOREIGN KEY(lead_id) REFERENCES leads(lead_id)
            )
        ''')
        conn.commit()
    logger.info("Approvals table initialized.")

def move_to_approval_queue():
    """
    Moves leads with status PERSONALIZED and demo_status READY to the approval queue.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        # Find leads ready for approval
        cursor.execute('''
            SELECT lead_id, business_name, lead_score, lead_tier,
                   email_message, whatsapp_message, demo_url, website_status
            FROM leads
            WHERE status = 'PERSONALIZED' AND demo_status = 'READY'
        ''')
        rows = cursor.fetchall()

        count = 0
        for row in rows:
            lead_id, name, score, tier, email, wa, demo, ws = row

            # Check if already in approval queue to avoid duplicates
            cursor.execute("SELECT 1 FROM approvals WHERE lead_id = ?", (lead_id,))
            if cursor.fetchone():
                continue

            cursor.execute('''
                INSERT INTO approvals (
                    lead_id, business_name, lead_score, lead_tier,
                    email_message, whatsapp_message, demo_url, website_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (lead_id, name, score, tier, email, wa, demo, ws))
            count += 1

        conn.commit()

    logger.info(f"Moved {count} leads to the approval queue.")
    return count

def add_to_approval_queue(lead: Lead):
    """
    Adds a specific lead to the approval queue.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        # Check if already in approval queue
        cursor.execute("SELECT 1 FROM approvals WHERE lead_id = ?", (lead.lead_id,))
        if cursor.fetchone():
            return False

        cursor.execute('''
            INSERT INTO approvals (
                lead_id, business_name, lead_score, lead_tier,
                email_message, whatsapp_message, demo_url, website_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (lead.lead_id, lead.business_name, lead.lead_score, lead.lead_tier,
               lead.email_message, lead.whatsapp_message, lead.demo_url, lead.website_status))
        conn.commit()
    logger.info(f"Lead {lead.business_name} added to approval queue for follow-up.")
    return True
