import sqlite3
from contextlib import contextmanager
from config import config
from models import Lead, LeadStatus
from utils.logger import logger

@contextmanager
def get_connection():
    conn = sqlite3.connect(config.DB_PATH)
    try:
        yield conn
    finally:
        conn.close()

def get_leads_by_status(statuses: list):
    """
    Returns leads that have specific statuses.
    Used for resuming stages.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        placeholder = ', '.join(['?'] * len(statuses))
        cursor.execute(f"SELECT * FROM leads WHERE status IN ({placeholder})", statuses)
        return cursor.fetchall()

def init_db():
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS leads (
                lead_id TEXT PRIMARY KEY,
                business_name TEXT NOT NULL,
                category TEXT,
                city TEXT,
                phone TEXT,
                address TEXT,
                website_url TEXT,
                website_status TEXT,
                email TEXT,
                instagram TEXT,
                facebook TEXT,
                lead_score INTEGER,
                lead_tier TEXT,
                qualification_reason TEXT,
                demo_url TEXT,
                demo_status TEXT,
                email_message TEXT,
                whatsapp_message TEXT,
                approval_status TEXT,
                email_status TEXT,
                whatsapp_status TEXT,
                source_url TEXT,
                raw_data TEXT,
                status TEXT,
                created_at TEXT,
                updated_at TEXT,
                error_log TEXT,
                quality_score INTEGER DEFAULT 0,
                followup_count INTEGER DEFAULT 0,
                last_contacted_at TEXT
            )
        ''')

        conn.commit()
    logger.info("Database initialized successfully.")

def save_lead(lead: Lead):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO leads (
                lead_id, business_name, category, city, phone, address,
                website_url, website_status, email, instagram, facebook,
                lead_score, lead_tier, qualification_reason, demo_url,
                demo_status, email_message, whatsapp_message,
                approval_status, email_status, whatsapp_status,
                source_url, raw_data, status, created_at, updated_at, error_log,
                quality_score, followup_count, last_contacted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            lead.lead_id, lead.business_name, lead.category, lead.city, lead.phone, lead.address,
            lead.website_url, lead.website_status, lead.email, lead.instagram, lead.facebook,
            lead.lead_score, lead.lead_tier, lead.qualification_reason, lead.demo_url,
            lead.demo_status, lead.email_message, lead.whatsapp_message,
            lead.approval_status, lead.email_status, lead.whatsapp_status,
            lead.source_url, lead.raw_data, lead.status.value, lead.created_at, lead.updated_at, lead.error_log,
            lead.quality_score, lead.followup_count, lead.last_contacted_at
        ))

        conn.commit()
    logger.info(f"Lead {lead.lead_id} saved/updated successfully.")

def get_lead(lead_id: str):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE lead_id = ?", (lead_id,))
        return cursor.fetchone()
