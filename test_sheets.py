import json
import os
from unittest.mock import MagicMock, patch
from models import Lead, LeadStatus
from app_logging.sheets_logger import sync_lead_to_sheets, setup_sheets, log_run_summary
from config import config

def test_sheets_integration():
    # Setup mock config
    config.GOOGLE_SHEET_ID = "mock_sheet_id_123"
    config.GOOGLE_CREDS_PATH = "mock_creds.json"

    print("--- Testing Google Sheets Integration (Mocked) ---")

    # Mocking gspread and google-auth
    with patch('app_logging.sheets_logger.get_sheets_client') as mock_get_client:
        # Mock the client, sheet, and worksheet objects
        mock_client = MagicMock()
        mock_sheet = MagicMock()
        mock_worksheet = MagicMock()

        mock_get_client.return_value = mock_client
        mock_client.open_by_key.return_value = mock_sheet
        mock_sheet.worksheet.return_value = mock_worksheet

        # Mock finding a lead (once found, once not)
        mock_worksheet.find.side_effect = [
            MagicMock(row=2), # First lead exists
            None              # Second lead doesn't exist
        ]

        # Setup "Leads" tab
        mock_worksheet.get_all_values.return_value = [["Lead ID", "Business Name", ...]]

        # Create 5 mock leads
        leads = [
            Lead(business_name="Test 1", category="Restaurant", city="Vadodara", phone="111", status=LeadStatus.VERIFIED),
            Lead(business_name="Test 2", category="Restaurant", city="Vadodara", phone="222", status=LeadStatus.VERIFIED),
            Lead(business_name="Test 3", category="Restaurant", city="Vadodara", phone="333", status=LeadStatus.VERIFIED),
            Lead(business_name="Test 4", category="Restaurant", city="Vadodara", phone="444", status=LeadStatus.VERIFIED),
            Lead(business_name="Test 5", category="Restaurant", city="Vadodara", phone="555", status=LeadStatus.VERIFIED),
        ]

        # 1. Setup Sheets
        print("Setting up sheets...")
        setup_sheets()

        # 2. Sync leads
        print("Syncing leads...")
        for l in leads:
            sync_lead_to_sheets(l)

        # 3. Log summary
        print("Logging run summary...")
        stats = {
            "discovered": 5,
            "qualified": 3,
            "hot": 2,
            "warm": 1,
            "demo_ready": 3,
            "errors": 0
        }
        log_run_summary("Vadodara", "restaurants", stats)

        print("\n--- Simulated Google Sheets Output ---")
        print("\n[Tab: Leads]")
        print("Lead ID | Business Name | Status | ...")
        for l in leads:
            action = "UPDATE" if leads.index(l) == 0 else "APPEND"
            print(f"{action} | {l.lead_id} | {l.business_name} | {l.status.value}")

        print("\n[Tab: Runs]")
        print(f"Date: {stats['discovered']} discovered, {stats['hot']} hot, {stats['demo_ready']} demo ready")

if __name__ == "__main__":
    test_sheets_integration()
