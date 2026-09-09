import os
from dotenv import load_dotenv
from utils.logger import logger

load_dotenv()

class Config:
    DB_PATH = os.getenv("DB_PATH", "leadhunter.db")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    SERPAPI_KEY = os.getenv("SERPAPI_KEY")
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
    GOOGLE_CREDS_PATH = os.getenv("GOOGLE_CREDS_PATH", "credentials.json")
    GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID")
    DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"

    # Outreach Settings
    SENDER_EMAIL = os.getenv("SENDER_EMAIL")
    GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
    WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
    WHATSAPP_PHONE_ID = os.getenv("WHATSAPP_PHONE_ID")

    # Rate Limits (per hour)
    MAX_EMAILS_PER_HOUR = int(os.getenv("MAX_EMAILS_PER_HOUR", "10"))
    MAX_WHATSAPP_PER_HOUR = int(os.getenv("MAX_WHATSAPP_PER_HOUR", "20"))

    # Discovery Limit
    MAX_LEADS = int(os.getenv("MAX_LEADS", "100"))

    # Follow-up Schedule (Days since last contact)
    FOLLOWUP_SCHEDULE = {
        1: 3,  # Follow-up 1 after 3 days
        2: 7,  # Follow-up 2 after 7 days
    }
    FOLLOWUP_STOP_DAY = 10
    MAX_FOLLOWUPS = 2

config = Config()
logger.info("Configuration loaded successfully.")
