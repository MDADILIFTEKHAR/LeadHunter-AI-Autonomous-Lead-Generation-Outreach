import gspread
from google.oauth2.service_account import Credentials
from config import config
from models import Lead
from utils.logger import logger
from utils.error_handler import error_handler
from datetime import datetime

# Column Headers for "Leads" sheet
LEAD_HEADERS = [
    "Lead ID", "Business Name", "Category", "City", "Phone", "Email",
    "Address", "Website", "Website Status", "Lead Score", "Lead Tier",
    "Qualification Reason", "Demo URL", "Demo Status", "Email Message",
    "WhatsApp Message", "Approval Status", "Email Status", "WhatsApp Status",
    "First Contacted At", "Last Contacted At", "Status", "Source", "Created At",
    "Updated At", "Error"
]

def get_sheets_client():
    """
    Authenticates and returns a gspread client.
    """
    def auth_call():
        scope = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_file(config.GOOGLE_CREDS_PATH, scopes=scope)
        return gspread.authorize(creds)

    try:
        return error_handler.retry_with_backoff(auth_call, "SHEETS_AUTH")
    except Exception as e:
        logger.error(f"Google Sheets authentication failed: {e}")
        return None

def setup_sheets():
    """
    Ensures the "Leads" and "Runs" tabs exist and have headers.
    """
    client = get_sheets_client()
    if not client:
        return False

    def setup_call():
        sheet = client.open_by_key(config.GOOGLE_SHEET_ID)

        # Ensure Leads tab exists
        try:
            leads_sheet = sheet.worksheet("Leads")
        except gspread.exceptions.WorksheetNotFound:
            leads_sheet = sheet.add_worksheet(title="Leads", rows="100", cols="26")

        if not leads_sheet.get_all_values():
            leads_sheet.append_row(LEAD_HEADERS)

        # Ensure Runs tab exists
        try:
            runs_sheet = sheet.worksheet("Runs")
        except gspread.exceptions.WorksheetNotFound:
            runs_sheet = sheet.add_worksheet(title="Runs", rows="100", cols="9")
            runs_sheet.append_row(["run_date", "city", "business_type", "discovered", "qualified", "hot", "warm", "demo_ready", "errors"])

        return True

    try:
        return error_handler.retry_with_backoff(setup_call, "SHEETS_SETUP")
    except Exception as e:
        logger.error(f"Error setting up Google Sheets: {e}")
        return False

def sync_lead_to_sheets(lead: Lead):
    """
    Syncs a single lead to the Google Sheet. Updates if exists, otherwise appends.
    """
    client = get_sheets_client()
    if not client:
        return False

    def sync_call():
        sheet = client.open_by_key(config.GOOGLE_SHEET_ID).worksheet("Leads")
        cell = sheet.find(lead.lead_id)
        row_data = [
            lead.lead_id, lead.business_name, lead.category, lead.city, lead.phone, lead.email,
            lead.address, lead.website_url, lead.website_status, lead.lead_score, lead.lead_tier,
            lead.qualification_reason, lead.demo_url, lead.demo_status, lead.email_message,
            lead.whatsapp_message, lead.approval_status, lead.email_status, lead.whatsapp_status,
            "", "", lead.status.value if hasattr(lead.status, 'value') else lead.status,
            lead.source_url, lead.created_at, lead.updated_at, lead.error_log
        ]

        if cell:
            sheet.update(f"A{cell.row}:Z{cell.row}", [row_data])
        else:
            sheet.append_row(row_data)
        return True

    try:
        return error_handler.retry_with_backoff(sync_call, lead.lead_id)
    except Exception as e:
        logger.error(f"Failed to sync lead {lead.lead_id} to sheets: {e}")
        return False

def log_run_summary(city: str, business_type: str, stats: dict):
    """
    Logs a summary of the run to the "Runs" tab.
    """
    client = get_sheets_client()
    if not client:
        return False

    def log_call():
        sheet = client.open_by_key(config.GOOGLE_SHEET_ID).worksheet("Runs")
        row = [
            datetime.now().isoformat(),
            city,
            business_type,
            stats.get("discovered", 0),
            stats.get("qualified", 0),
            stats.get("hot", 0),
            stats.get("warm", 0),
            stats.get("demo_ready", 0),
            stats.get("errors", 0)
        ]
        sheet.append_row(row)
        return True

    try:
        return error_handler.retry_with_backoff(log_call, "RUN_SUMMARY")
    except Exception as e:
        logger.error(f"Failed to log run summary: {e}")
        return False
