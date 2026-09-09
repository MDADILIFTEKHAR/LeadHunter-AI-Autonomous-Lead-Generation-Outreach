import json
from serpapi import GoogleSearch
from config import config
from database import save_lead, get_lead
from models import Lead, LeadStatus
from utils.logger import logger
from utils.error_handler import error_handler

def discover_leads(city: str, business_type: str, max_results: int = 10, include_existing: bool = False):
    """
    Discovers leads using SerpAPI Google Maps search.
    """
    if not config.SERPAPI_KEY:
        logger.error("SERPAPI_KEY is not configured in .env")
        print("Error: SERPAPI_KEY is missing. Please add it to your .env file.")
        return []

    params = {
        "engine": "google_maps",
        "q": f"{business_type} in {city}",
        "type": "search",
        "api_key": config.SERPAPI_KEY,
        "num": max_results
    }

    def call_serpapi():
        search = GoogleSearch(params)
        return search.get_dict()

    try:
        # Wrap the API call with retry logic
        # Since we don't have a lead_id yet for the overall search, we use a generic ID
        results = error_handler.retry_with_backoff(call_serpapi, "SEARCH_QUERY")

        if results is None:
            print("Failed to fetch results from SerpAPI after retries.")
            return []

        if "error" in results:
            # error_handler already logged it if it was an exception,
            # but SerpAPI sometimes returns errors in the dict.
            err_msg = results["error"]
            category = error_handler.classify_error(Exception(err_msg))
            if category == "AUTH_ERROR":
                print(f"CRITICAL: {err_msg}")
                return []
            if category == "RATE_LIMIT":
                print(f"Rate limit hit: {err_msg}")
                return []

        local_results = results.get("local_results", [])
        if not local_results:
            logger.info(f"No results found for {business_type} in {city}.")
            print("No results found.")
            return []

        saved_leads = []
        for item in local_results[:max_results]:
            business_name = item.get("title")
            category = item.get("category")
            phone = item.get("phone")
            address = item.get("address")
            website = item.get("website")

            metadata = {
                "rating": item.get("rating"),
                "reviews": item.get("reviews"),
                "google_maps_url": item.get("link"),
                "source_url": item.get("website")
            }

            if not business_name or not phone or not address:
                logger.warning(f"Skipping {business_name} due to missing listing data (name, phone, or address).")
                continue

            lead = Lead(
                business_name=business_name,
                category=category or "Unknown",
                city=city,
                phone=phone,
                address=address,
                website_url=website,
                raw_data=json.dumps(metadata),
                source_url=metadata["google_maps_url"],
                status=LeadStatus.DISCOVERED
            )

            if get_lead(lead.lead_id):
                logger.info(f"Skipping duplicate lead: {business_name} ({lead.lead_id})")
                if include_existing:
                    saved_leads.append(lead)
                continue

            save_lead(lead)
            saved_leads.append(lead)
            logger.info(f"Discovered and saved lead: {business_name}")

        return saved_leads

    except Exception as e:
        logger.error(f"Unexpected error during discovery: {str(e)}")
        print(f"An unexpected error occurred: {e}")
        return []
