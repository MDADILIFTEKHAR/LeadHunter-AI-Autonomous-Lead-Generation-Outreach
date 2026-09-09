from database import init_db, save_lead
from models import Lead, LeadStatus
from outreach.email_sender import send_emails
from outreach.whatsapp_sender import send_whatsapp
import sqlite3
import os
from unittest.mock import patch

def test():
    # Reset DB
    if os.path.exists("leadhunter.db"):
        os.remove("leadhunter.db")
    init_db()

    # Create 3 leads that are APPROVED and have demo URLs
    test_leads = [
        Lead(
            business_name=f"Restaurant {i}",
            category="Restaurant",
            city="Vadodara",
            phone="9876543210",
            email=f"test{i}@example.com",
            status=LeadStatus.APPROVED,
            demo_url=f"http://demo.com/res{i}",
            email_message=f"Subject: Hello {i}\n\nBody: Welcome to our service!",
            whatsapp_message=f"Hi {i}, want a website?",
            demo_status="READY"
        ) for i in range(1, 4)
    ]
    # Give them unique IDs for the test
    for i, l in enumerate(test_leads):
        l.lead_id = f"lead_{i}"
        save_lead(l)

    print("--- Running Outreach (DRY_RUN Mode) ---")

    # Mock verify_demo_url to always return True so we can test the sending logic
    with patch('outreach.email_sender.verify_demo_url', return_value=True), \
         patch('outreach.whatsapp_sender.verify_demo_url', return_value=True):

        # Test Emails
        email_count = send_emails()
        print(f"Emails processed: {email_count}")

        # Test WhatsApp
        wa_count = send_whatsapp()
        print(f"WhatsApp processed: {wa_count}")

    print("\n--- Final Status in DB ---")
    conn = sqlite3.connect("leadhunter.db")
    cursor = conn.cursor()
    cursor.execute("SELECT business_name, email_status, whatsapp_status FROM leads")
    rows = cursor.fetchall()
    for row in rows:
        print(f"Business: {row[0]:<15} | Email: {row[1]:<12} | WhatsApp: {row[2]}")
    conn.close()

if __name__ == "__main__":
    test()
