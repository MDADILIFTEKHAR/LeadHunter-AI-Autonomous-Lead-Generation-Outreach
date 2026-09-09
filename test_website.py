from database import init_db, save_lead, get_connection
from models import Lead, LeadStatus
from processing.website_checker import process_website_verification
import sqlite3
import json

def test():
    # Reset DB
    import os
    if os.path.exists("leadhunter.db"):
        os.remove("leadhunter.db")
    init_db()

    # Mock leads with different website scenarios
    test_leads = [
        Lead(
            business_name="Real Business",
            category="Restaurant",
            city="Vadodara",
            phone="1234567890",
            website_url="https://www.google.com", # Will be VALID (content check will likely fail unless I mock, but let's see)
            status=LeadStatus.DISCOVERED
        ),
        Lead(
            business_name="Social Cafe",
            category="Restaurant",
            city="Vadodara",
            phone="1234567891",
            website_url="https://facebook.com/socialcafe",
            status=LeadStatus.DISCOVERED
        ),
        Lead(
            business_name="Directory Eats",
            category="Restaurant",
            city="Vadodara",
            phone="1234567892",
            website_url="https://www.justdial.com/Vadodara/Restaurant",
            status=LeadStatus.DISCOVERED
        ),
        Lead(
            business_name="Broken Bistro",
            category="Restaurant",
            city="Vadodara",
            phone="1234567893",
            website_url="https://this-website-does-not-exist-12345.com",
            status=LeadStatus.DISCOVERED
        ),
        Lead(
            business_name="No Web Diner",
            category="Restaurant",
            city="Vadodara",
            phone="1234567894",
            website_url=None,
            status=LeadStatus.DISCOVERED
        )
    ]

    for l in test_leads:
        save_lead(l)

    print("--- Running Website Verification ---")
    process_website_verification(batch_size=5)

    print("\n--- Results ---")
    conn = sqlite3.connect("leadhunter.db")
    cursor = conn.cursor()
    cursor.execute("SELECT business_name, website_url, website_status, status FROM leads")
    rows = cursor.fetchall()
    for row in rows:
        print(f"Name: {row[0]:<15} | URL: {str(row[1]):<30} | Status: {row[2]:<15} | LeadStatus: {row[3]}")
    conn.close()

if __name__ == "__main__":
    test()
