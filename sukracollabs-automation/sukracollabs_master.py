# Sukracollabs Master Local Automation - Trending Businesses Edition
# This system sends personalized outreach to trending businesses in Dehradun.

import smtplib
import json
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# ================= CONFIGURATION =================
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "")
SENDER_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
DATABASE_FILE = "leads_database.json"
# ==================================================

def load_database():
    if os.path.exists(DATABASE_FILE):
        with open(DATABASE_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_database(db):
    with open(DATABASE_FILE, 'w') as f:
        json.dump(db, f, indent=4)

def get_trending_leads():
    print("🔍 Loading Trending Businesses in Dehradun...")
    # These are the 10 high-value leads identified.
    # Note: Emails are placeholders; in production, these are fetched via API/Scraping.
    return [
        {"name": "DoonCabs", "contact": "Owner", "email": "info@dooncabs.com", "style": "A", "issue": "outdated static tech"},
        {"name": "Doon Bakers", "contact": "Manager", "email": "contact@doonbakers.in", "style": "A", "issue": "poor mobile checkout"},
        {"name": "Mr Care Pharmacy", "contact": "Owner", "email": "support@mrcarepharmacy.com", "style": "B", "issue": "lack of instant trust/speed"},
        {"name": "Fresh1Kg", "contact": "Manager", "email": "hello@fresh1kg.com", "style": "A", "issue": "clunky mobile UI/UX"},
        {"name": "Hotel Aketa", "contact": "Owner", "email": "reservations@hotelaketa.com", "style": "B", "issue": "poor direct booking flow"},
        {"name": "Foresta Cafe", "contact": "Owner", "email": "info@forestacafe.com", "style": "C", "issue": "low-quality atmospheric visuals"},
        {"name": "Aristella Cafe", "contact": "Manager", "email": "hello@aristella.in", "style": "C", "issue": "PDF Menus (hard to read)"},
        {"name": "Fitness Palace", "contact": "Owner", "email": "info@thefitnesspalace.in", "style": "C", "issue": "weak lead capture"},
        {"name": "GripFive Studio", "contact": "Owner", "email": "contact@gripfive.in", "style": "C", "issue": "missing client result proofs"},
        {"name": "Cafe Laata", "contact": "Manager", "email": "info@cafelaata.com", "style": "C", "issue": "confusing UX/Usability"},
    ]

def get_template(lead):
    style = lead['style']
    name = lead['name']
    contact = lead['contact']
    issue = lead['issue']

    if style == "A":
        subject = f"A quick observation regarding {name}’s website"
        body = f"Hi {contact},\n\nI was checking out {name} online today. You have a fantastic reputation in Dehradun, but I noticed something that is likely costing you customers: {issue}.\n\nIn 2026, if a customer has to wait more than 3 seconds for a page to load, they leave and go to a competitor.\n\nI run Sukracollabs, and we specialize in 'Conversion Design.' We don't just make sites look pretty; we make them sell. I’ve already identified 3 specific areas where we can increase your orders.\n\nDo you have 5 minutes this week for a quick chat?\n\nBest,\n\nMd Adil Iftekhar\nFounder, Sukracollabs"

    elif style == "B":
        subject = f"Enhancing the digital trust for {name}"
        body = f"Hi {contact},\n\nWhile researching the best services in Dehradun, {name} stood out for its quality. However, your current website doesn't yet reflect the premium level of service you provide in person due to {issue}.\n\nFor a business in your sector, the website is the first 'handshake' with the customer. If the design feels outdated, potential clients may question the quality of the service.\n\nAt Sukracollabs, we build high-authority digital identities for premium brands. I can help you implement a modern, trust-focused design.\n\nWould you be open to a brief call to see a mockup of how we can elevate your brand?\n\nBest,\n\nMd Adil Iftekhar\nFounder, Sukracollabs"

    else: # Style C
        subject = f"Bringing the {name} experience to the web"
        body = f"Hi {contact},\n\nI love the vibe at {name}—it's clearly one of the most trending spots in Dehradun. But looking at your website, there is a gap between the amazing experience you offer in person and the experience you offer online, specifically {issue}.\n\nFor your business, the website should be a 'visual teaser' that makes people crave the experience. Currently, your site is missing the 'Wow' factor.\n\nI run Sukracollabs, and we specialize in 'Experience Design.' We create atmospheric, high-def websites that capture the true energy of your business.\n\nI have a couple of ideas to make your site as inviting as your physical location. Do you have 5 minutes to chat this Thursday?\n\nBest,\n\nMd Adil Iftekhar\nFounder, Sukracollabs"

    return subject, body

def send_email(lead):
    subject, body = get_template(lead)

    msg = MIMEMultipart()
    msg['From'] = SENDER_EMAIL
    msg['To'] = lead['email']
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))

    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f"❌ Failed to send to {lead['name']}: {e}")
        return False

def main():
    db = load_database()
    leads = get_trending_leads()

    print(f"🚀 Starting Sukracollabs Trending Outreach...")
    print(f"Found {len(leads)} high-value trending businesses. Processing...\n")

    sent_count = 0
    for lead in leads:
        clinic_name = lead['name']

        if clinic_name in db:
            print(f"⏭️  Skipping {clinic_name} (Already contacted on {db[clinic_name]})")
            continue

        print(f"📧 Sending personalized {lead['style']}-Style email to {clinic_name}...")
        if send_email(lead):
            from datetime import datetime
            db[clinic_name] = datetime.now().strftime("%Y-%m-%d %H:%M")
            sent_count += 1
        else:
            print(f"⚠️  Could not send to {clinic_name}")

    save_database(db)
    print(f"\n✅ Process Complete! {sent_count} trending business emails sent today.")

if __name__ == "__main__":
    main()
