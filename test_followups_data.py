import sqlite3
from datetime import datetime, timedelta
from database import get_connection

def setup_test_followups():
    with get_connection() as conn:
        cursor = conn.cursor()

        # Lead 1: Due for Follow-up 1 (Sent 4 days ago)
        date_4_days_ago = (datetime.now() - timedelta(days=4)).isoformat()
        cursor.execute('''
            INSERT OR REPLACE INTO leads (
                lead_id, business_name, category, city, phone, status, last_contacted_at, followup_count, whatsapp_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', ("test_1", "Test Bistro 1", "Restaurant", "Vadodara", "1234567890", "SENT", date_4_days_ago, 0, "Hello! We saw your business..."))

        # Lead 2: Due for Follow-up 2 (Sent 8 days ago, already had 1 follow-up)
        date_8_days_ago = (datetime.now() - timedelta(days=8)).isoformat()
        cursor.execute('''
            INSERT OR REPLACE INTO leads (
                lead_id, business_name, category, city, phone, status, last_contacted_at, followup_count, whatsapp_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', ("test_2", "Test Cafe 2", "Cafe", "Vadodara", "0987654321", "SENT", date_8_days_ago, 1, "Following up on our last message..."))

        # Lead 3: Not due yet (Sent 1 day ago)
        date_1_day_ago = (datetime.now() - timedelta(days=1)).isoformat()
        cursor.execute('''
            INSERT OR REPLACE INTO leads (
                lead_id, business_name, category, city, phone, status, last_contacted_at, followup_count, whatsapp_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', ("test_3", "Test Diner 3", "Diner", "Vadodara", "1122334455", "SENT", date_1_day_ago, 0, "Initial outreach..."))

        # Lead 4: Replied (Should be skipped)
        cursor.execute('''
            INSERT OR REPLACE INTO leads (
                lead_id, business_name, category, city, phone, status, last_contacted_at, followup_count, whatsapp_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', ("test_4", "Test Pub 4", "Pub", "Vadodara", "6677889900", "REPLIED", date_4_days_ago, 0, "Initial outreach..."))

        conn.commit()
        print("Test follow-up data injected successfully.")

if __name__ == "__main__":
    setup_test_followups()
