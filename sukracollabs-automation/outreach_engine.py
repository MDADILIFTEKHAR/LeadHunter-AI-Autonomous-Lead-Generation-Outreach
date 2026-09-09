# Outreach Engine - Sukracollabs Automation
# This script sends personalized, high-converting emails to the leads found by the Lead Hunter.

import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

SENDER_EMAIL = os.getenv("SENDER_EMAIL", "")
SENDER_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")

def get_template(lead):
    # Professional template for dentists with NO website
    return f"""
Hi {lead['doctor']},

I was researching top-rated dental clinics in Dehradun and was very impressed by the incredible feedback your patients have left for {lead['name']}—your reputation for quality care is clear.

However, I noticed that you don't currently have a dedicated professional website.

In the dental industry, trust is everything. A professional website acts as a '24/7 Receptionist'—allowing new patients to book appointments instantly and see your expertise before they even call.

I run Sukracollabs, and we specialize in building high-growth websites for healthcare providers.

Would you be open to a 5-minute chat this week to see how we can turn your online presence into a patient-growth engine?

Best regards,

Md Adil Iftekhar
Founder, Sukracollabs
mdadilali821@gmail.com
"""

def send_email(lead):
    subject = f"Quick question regarding {lead['name']}’s online presence"
    body = get_template(lead)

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
        print(f"Error sending to {lead['name']}: {e}")
        return False

if __name__ == "__main__":
    # Example lead from the lead_hunter
    test_lead = {"name": "Sai Dental Care", "doctor": "Dr. Shivanii", "email": "contact@saidental.com"}
    success = send_email(test_lead)
    if success:
        print("Demo email sent successfully!")
    else:
        print("Demo email failed.")
