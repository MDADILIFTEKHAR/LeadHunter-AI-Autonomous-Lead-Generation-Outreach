from discovery.serpapi_search import discover_leads
from database import get_connection
import sqlite3

def test():
    city = "Vadodara"
    business_type = "restaurants"
    max_results = 5

    print(f"--- Starting Discovery for {business_type} in {city} ---")
    leads = discover_leads(city, business_type, max_results)

    print("\n--- Discovery Results ---")
    if not leads:
        print("No leads discovered or an error occurred.")
    else:
        for lead in leads:
            print(f"Saved: {lead.business_name} | Phone: {lead.phone} | ID: {lead.lead_id}")

    print("\n--- Leads in SQLite ---")
    conn = sqlite3.connect("leadhunter.db")
    cursor = conn.cursor()
    cursor.execute("SELECT business_name, phone, status FROM leads")
    rows = cursor.fetchall()
    for row in rows:
        print(row)
    conn.close()

if __name__ == "__main__":
    test()
