from models import Lead, LeadStatus
from database import init_db, save_lead
from processing.deduplicate import deduplicate_leads
import json
import os

def test():
    # Clean start
    if os.path.exists("leadhunter.db"):
        os.remove("leadhunter.db")

    init_db()

    # Mock Leads for Vadodara Restaurants
    # 1. Original Lead
    lead1 = Lead(
        business_name="The Royal Treat",
        category="Restaurant",
        city="Vadodara",
        phone="9876543210",
        address="123 MG Road, Vadodara",
        website_url="https://royaltreat.com",
        raw_data=json.dumps({"rating": 4.5, "reviews": 150})
    )

    # 2. Duplicate of lead1 (Same name, address, phone)
    lead2 = Lead(
        business_name="Royal Treat Ltd",
        category="Restaurant",
        city="Vadodara",
        phone="+91 98765 43210",
        address="123 MG Road, Vadodara",
        website_url="www.royaltreat.com/",
        raw_data=json.dumps({"rating": 4.5, "reviews": 150})
    )

    # 3. Branch of lead1 (Same name, DIFFERENT address)
    lead3 = Lead(
        business_name="The Royal Treat",
        category="Restaurant",
        city="Vadodara",
        phone="9000011111",
        address="456 Sayajigunj, Vadodara",
        website_url="https://royaltreat-branch2.com",
        raw_data=json.dumps({"rating": 4.0, "reviews": 5})
    )

    # 4. Low quality lead
    lead4 = Lead(
        business_name="Quick Bite",
        category="Restaurant",
        city="Vadodara",
        phone="123", # Invalid phone
        address=None,
        website_url=None,
        raw_data=json.dumps({"rating": 3.0, "reviews": 2})
    )

    # 5. High quality lead
    lead5 = Lead(
        business_name="Spice Garden",
        category="Restaurant",
        city="Vadodara",
        phone="9998887776",
        address="789 Alkapuri, Vadodara",
        website_url="https://spicegarden.in",
        email="info@spicegarden.in",
        raw_data=json.dumps({"rating": 4.8, "reviews": 250})
    )

    # Save first lead to DB to set up the "existing" records
    save_lead(lead1)

    # New batch to process
    batch = [lead2, lead3, lead4, lead5]

    print("--- Processing Leads (Normalization, Scoring, Deduplication) ---")
    results = deduplicate_leads(batch)

    print("\n--- Results ---")
    print(f"{'Business Name':<20} | {'Status':<12} | {'Score':<6} | {'Lead ID'}")
    print("-" * 60)
    for l in results:
        print(f"{l.business_name:<20} | {l.status.value:<12} | {l.quality_score:<6} | {l.lead_id}")

if __name__ == "__main__":
    test()
