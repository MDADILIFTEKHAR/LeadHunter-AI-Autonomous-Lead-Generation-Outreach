from database import init_db, save_lead
from models import Lead, LeadStatus
from approval.approval_queue import init_approval_table, move_to_approval_queue
from approval.approval_viewer import process_approval
import sqlite3
import json
import os

def test():
    # Reset DB
    if os.path.exists("leadhunter.db"):
        os.remove("leadhunter.db")
    init_db()
    init_approval_table()

    # Create 5 leads that are ready for approval
    # Requirements: Status PERSONALIZED and demo_status READY
    test_leads = [
        Lead(
            business_name=f"Restaurant {i}",
            category="Restaurant",
            city="Vadodara",
            phone=f"9876543{i}0",
            website_status="NO_WEBSITE",
            status=LeadStatus.PERSONALIZED,
            demo_status="READY",
            email_message=f"Subject: Hello {i}\n\nBody: We can help you grow!",
            whatsapp_message=f"Hi {i}, want a website?",
            lead_tier="HOT",
            lead_score=80,
            demo_url=f"http://demo.com/res{i}"
        ) for i in range(1, 6)
    ]

    for l in test_leads:
        save_lead(l)

    print("--- Step 1: Moving leads to approval queue ---")
    moved = move_to_approval_queue()
    print(f"Moved {moved} leads to queue.")

    print("\n--- Step 2: Processing Approvals (Simulated) ---")
    # We will simulate approving lead 1 and 3, rejecting lead 2, and skipping 4, 5
    # In the real viewer, this is interactive. Here we call the function directly.

    # Let's find the IDs from the DB first
    conn = sqlite3.connect("leadhunter.db")
    cursor = conn.cursor()
    cursor.execute("SELECT approval_id FROM approvals")
    ids = [row[0] for row in cursor.fetchall()]

    # Approve first lead
    process_approval(ids[0], 'A', "Looks great!")
    # Reject second lead
    process_approval(ids[1], 'R', "Bad quality")
    # Approve third lead
    process_approval(ids[2], 'A', "Approved")

    print("\n--- Final Approval Status in DB ---")
    cursor.execute("SELECT approval_id, lead_id, approval_status FROM approvals")
    for row in cursor.fetchall():
        print(f"AppID: {row[0]} | LeadID: {row[1]} | Status: {row[2]}")

    print("\n--- Final Lead Status in DB ---")
    cursor.execute("SELECT business_name, status FROM leads")
    for row in cursor.fetchall():
        print(f"Business: {row[0]:<15} | Status: {row[1]}")

    conn.close()

if __name__ == "__main__":
    test()
