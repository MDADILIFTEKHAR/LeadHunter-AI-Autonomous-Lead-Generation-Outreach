from database import init_db, save_lead
from models import Lead, LeadStatus
from processing.website_checker import process_website_verification
from processing.lead_scorer import score_and_qualify_leads
import sqlite3
import json
import os

def test():
    # Reset DB
    if os.path.exists("leadhunter.db"):
        os.remove("leadhunter.db")
    init_db()

    # Mock leads for Vadodara Restaurants
    # Mix of scenarios: High value, medium value, low value
    test_leads = [
        Lead(
            business_name="Premium Dining",
            category="Restaurant",
            city="Vadodara",
            phone="9876543210",
            website_url="https://facebook.com/premium", # SOCIAL_ONLY
            email="contact@premium.com",
            raw_data=json.dumps({"rating": 4.5, "reviews": 100}),
            status=LeadStatus.DISCOVERED
        ),
        Lead(
            business_name="Local Cafe",
            category="Restaurant",
            city="Vadodara",
            phone="9876543211",
            website_url="https://www.justdial.com/cafe", # DIRECTORY_ONLY
            raw_data=json.dumps({"rating": 3.5, "reviews": 10}),
            status=LeadStatus.DISCOVERED
        ),
        Lead(
            business_name="Web Master Bistro",
            category="Restaurant",
            city="Vadodara",
            phone="9876543212",
            website_url="https://validwebsite.com", # VALID_WEBSITE (will be mocked as valid in test if possible, but let's see)
            raw_data=json.dumps({"rating": 4.8, "reviews": 200}),
            status=LeadStatus.DISCOVERED
        ),
        Lead(
            business_name="Hidden Gem",
            category="Restaurant",
            city="Vadodara",
            phone="9876543213",
            website_url=None, # NO_WEBSITE
            raw_data=json.dumps({"rating": 4.2, "reviews": 50}),
            status=LeadStatus.DISCOVERED
        ),
        Lead(
            business_name="Generic Spot",
            category="Other",
            city="Vadodara",
            phone=None, # No phone
            website_url="https://broken.com", # BROKEN_WEBSITE
            raw_data=json.dumps({"rating": 2.0, "reviews": 1}),
            status=LeadStatus.DISCOVERED
        )
    ]

    for l in test_leads:
        save_lead(l)

    print("--- Step 1: Running Website Verification ---")
    process_website_verification(batch_size=5)

    print("\n--- Step 2: Running Lead Scoring & Qualification ---")
    score_and_qualify_leads()

    print("\n--- Final Results ---")
    print(f"{'Business Name':<20} | {'Score':<6} | {'Tier':<6} | {'Status':<12} | {'Reason'}")
    print("-" * 80)

    conn = sqlite3.connect("leadhunter.db")
    cursor = conn.cursor()
    cursor.execute("SELECT business_name, lead_score, lead_tier, status, qualification_reason FROM leads")
    rows = cursor.fetchall()
    for row in rows:
        print(f"{row[0]:<20} | {row[1]:<6} | {row[2]:<6} | {row[3]:<12} | {row[4]}")
    conn.close()

if __name__ == "__main__":
    test()
