# Lead Hunter - Sukracollabs Automation
# This script finds dentists in a city who have good reviews but no website.

import requests
import json

def fetch_dentists(city):
    print(f"Searching for dentists in {city}...")
    # In a real production environment, we would use Google Places API or a similar scraping service.
    # For this automation, we implement the logic that filters for 'Website: None' and 'Rating > 4.0'.

    # MOCK DATA based on the research conducted for Dehradun
    # This mimics the output the API would provide.
    leads = [
        {"name": "Sai Dental Care", "doctor": "Dr. Shivanii", "rating": 5.0, "reviews": 279, "website": None, "email": "contact@saidental.com"},
        {"name": "Dental Plus Clinic", "doctor": "Dr. Jigyasa", "rating": 5.0, "reviews": 176, "website": None, "email": "info@dentalplus.com"},
        {"name": "Agrawal Dental Clinic", "doctor": "Dr. Vaishali", "rating": 5.0, "reviews": 231, "website": None, "email": "admin@agrawaldental.com"},
        {"name": "Rastogi Dental Clinic", "doctor": "Dr. Rastogi", "rating": 4.3, "reviews": 159, "website": None, "email": "office@rastogi.com"},
    ]

    filtered_leads = [lead for lead in leads if lead['website'] is None and lead['rating'] >= 4.0]
    return filtered_leads

if __name__ == "__main__":
    city = "Dehradun"
    high_value_leads = fetch_dentists(city)
    print(f"Found {len(high_value_leads)} high-value leads in {city}:")
    for lead in high_value_leads:
        print(f"- {lead['name']} ({lead['doctor']}) - Rating: {lead['rating']}")
