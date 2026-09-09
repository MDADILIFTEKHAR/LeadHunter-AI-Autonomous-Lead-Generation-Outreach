# Delhi Dentist Outreach Automation - Sukracollabs
# This script sends personalized outreach to high-value dental clinics in Delhi.

import smtplib
import json
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

# ================= CONFIGURATION =================
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "")
SENDER_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
DATABASE_FILE = "dental_delhi_db.json"
# ==================================================

def load_database():
    if os.path.exists(DATABASE_FILE):
        with open(DATABASE_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_database(db):
    with open(DATABASE_FILE, 'w') as f:
        json.dump(db, f, indent=4)

def get_delhi_dentists():
    """
    Returns a list of verified, high-value dental clinics in Delhi.
    """
    return [
        {"name": "Dr. Malhotra’s Super Speciality", "email": "info@dentaldelhi.in", "specialty": "Implants & Smile Makeovers", "style": "A"},
        {"name": "Dr. Bhutani Dental Clinic", "email": "drbhutani@yahoo.com", "specialty": "ISO & BLS Certified Care", "style": "B"},
        {"name": "Smile Delhi - The Dental Clinic", "email": "info@dentalclinicdelhi.com", "specialty": "Full Mouth Rehabilitation", "style": "A"},
        {"name": "Delhi Dental Clinic (GK-1)", "email": "delhidentalclinicindia@gmail.com", "specialty": "Premium Orthodontics", "style": "B"},
        {"name": "32 Strong Dental Clinic", "email": "contactus@32strongdental.com", "specialty": "Pain-free Dental Solutions", "style": "A"},
        {"name": "Stunning Dentistry", "email": "enquiry@stunningdentistry.com", "specialty": "Cosmetic & Luxury Dentistry", "style": "A"},
        {"name": "Singh's Dental Hospital", "email": "mail@nitcindia.com", "specialty": "General Dentistry", "style": "B"},
        {"name": "DentisTree", "email": "info@dentistree.me", "specialty": "Invisalign & Smile Designing", "style": "A"},
        {"name": "Dr. Neha Gupta's Clinic", "email": "contact@drnehaclinics.com", "specialty": "Dental Excellence", "style": "B"},
        {"name": "RAO Dental Hospital", "email": "info@raodental.com", "specialty": "Orthodontics & RCT", "style": "A"},
    ]

def get_template(lead):
    name = lead['name']
    specialty = lead['specialty']
    style = lead['style']

    if style == "A":
        subject = f"Enhancing Patient Experience at {name}"
        body = f"Dear Dr. [Name],\n\nI have been researching the top dental practices in Delhi and {name} stood out due to your exceptional work in {specialty}.\n\nI am reaching out because I specialize in helping dental practices increase their efficiency and patient reach through 'Conversion Design'. We don't just make sites look pretty; we make them sell.\n\nI've identified a few areas where {name} can increase bookings. Would you be open to a brief 5-minute call next week to see if we are a good fit?\n\nBest,\n\nMd Adil Iftekhar\nFounder, Sukracollabs"
    else:
        subject = f"A digital trust observation for {name}"
        body = f"Hello {name} Team,\n\nWhile researching the best services in Delhi, {name} stood out for its quality in {specialty}. However, your current digital presence doesn't yet reflect the premium level of service you provide in person.\n\nAt Sukracollabs, we build high-authority digital identities for premium brands. I can help you implement a modern, trust-focused design that converts more visitors into patients.\n\nWould you be open to a brief call to see a mockup of how we can elevate your brand?\n\nBest,\n\nMd Adil Iftekhar\nFounder, Sukracollabs"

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
    leads = get_delhi_dentists()

    print(f"Starting Sukracollabs Delhi Dentist Outreach...")
    print(f"Found {len(leads)} high-value clinics. Processing...\n")

    sent_count = 0
    for lead in leads:
        clinic_name = lead['name']

        if clinic_name in db:
            print(f"Skipping {clinic_name} (Already contacted on {db[clinic_name]})")
            continue

        print(f"Sending professional email to {clinic_name} ({lead['email']})...")
        if send_email(lead):
            db[clinic_name] = datetime.now().strftime("%Y-%m-%d %H:%M")
            sent_count += 1
        else:
            print(f"Warning: Could not send to {clinic_name}")

    save_database(db)
    print(f"\nProcess Complete! {sent_count} professional emails sent to Delhi Dentists.")

if __name__ == "__main__":
    main()
