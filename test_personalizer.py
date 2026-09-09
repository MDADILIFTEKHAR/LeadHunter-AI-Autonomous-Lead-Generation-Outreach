from database import init_db, save_lead
from models import Lead, LeadStatus
from ai import personalizer
import sqlite3
import json
import os
from unittest.mock import MagicMock, patch
from config import config

def test():
    # Mock API Key
    config.ANTHROPIC_API_KEY = "sk-ant-mock-key-123"

    # Reset DB
    if os.path.exists("leadhunter.db"):
        os.remove("leadhunter.db")
    init_db()

    # Create 3 HOT leads
    test_leads = [
        Lead(
            business_name="Royal Palace",
            category="Restaurant",
            city="Vadodara",
            phone="9876543210",
            website_status="NO_WEBSITE",
            raw_data=json.dumps({"rating": 4.5, "reviews": 100}),
            status=LeadStatus.QUALIFIED,
            lead_tier="HOT"
        ),
        Lead(
            business_name="Urban Cafe",
            category="Restaurant",
            city="Vadodara",
            phone="9876543211",
            website_status="SOCIAL_ONLY",
            instagram="instagram.com/urbancafe",
            raw_data=json.dumps({"rating": 4.2, "reviews": 80}),
            status=LeadStatus.QUALIFIED,
            lead_tier="HOT"
        ),
        Lead(
            business_name="Elite Clinic",
            category="Clinic",
            city="Vadodara",
            phone="9876543212",
            website_status="BROKEN_WEBSITE",
            raw_data=json.dumps({"rating": 4.8, "reviews": 120}),
            status=LeadStatus.QUALIFIED,
            lead_tier="HOT"
        )
    ]

    for l in test_leads:
        save_lead(l)

    print("--- Running AI Personalization ---")

    # Mocking Anthropic API
    with patch('ai.personalizer.Anthropic') as MockAnthropic:
        mock_client = MagicMock()
        MockAnthropic.return_value = mock_client

        mock_responses = [
            MagicMock(content=[MagicMock(text=json.dumps({
                "email_subject": "Grow Royal Palace online 🚀",
                "email_body": "Namaste! I noticed Royal Palace in Vadodara has a great reputation. It's a shame you don't have a website yet. Customers are searching for you online! I've created a demo of how your site could look: {{DEMO_URL}}",
                "whatsapp_message": "Hi! I love what you're doing with Royal Palace. Noticed you don't have a website yet—would you like to see a quick demo of how one could grow your business? {{DEMO_URL}}"
            }))]),
            MagicMock(content=[MagicMock(text=json.dumps({
                "email_subject": "Upgrade Urban Cafe's Web Presence",
                "email_body": "Hello! I see you're very active on Instagram, which is great! However, a professional website would help your customers in Vadodara find your menu and book tables faster. Check out this concept: {{DEMO_URL}}",
                "whatsapp_message": "Hey! Your Instagram looks amazing. A dedicated website could turn those followers into more customers. Interested in seeing a demo? {{DEMO_URL}}"
            }))]),
            MagicMock(content=[MagicMock(text=json.dumps({
                "email_subject": "Urgent: Elite Clinic Website Issue",
                "email_body": "Hello. I was trying to visit the Elite Clinic website but noticed it seems to be down. This might be costing you patients. I've designed a fresh, modern version for you: {{DEMO_URL}}",
                "whatsapp_message": "Hi there! Noticed the Elite Clinic site is down. I've already drafted a modern replacement for you to check out: {{DEMO_URL}}. Shall we chat?"
            }))])
        ]
        mock_client.messages.create.side_effect = mock_responses

        personalizer.personalize_qualified_leads()

    print("\n--- Generated Messages ---")
    conn = sqlite3.connect("leadhunter.db")
    cursor = conn.cursor()
    cursor.execute("SELECT business_name, email_message, whatsapp_message FROM leads WHERE status = 'PERSONALIZED'")
    rows = cursor.fetchall()
    for row in rows:
        print(f"\nBusiness: {row[0]}")
        print(f"Email:\n{row[1]}")
        print(f"WhatsApp:\n{row[2]}")
        print("-" * 40)
    conn.close()

if __name__ == "__main__":
    test()
