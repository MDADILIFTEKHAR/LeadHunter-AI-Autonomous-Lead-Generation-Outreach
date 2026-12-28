import os
import time
import json
import httpx
from config import config
from database import save_lead, get_connection
from models import Lead, LeadStatus
from utils.logger import logger
from utils.error_handler import error_handler

# OpenRouter configuration
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL_NAME = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001")

SYSTEM_PROMPT = (
    "You are a professional web design consultant in India. Generate concise, natural outreach messages. "
    "Use only the provided business data. Never invent services, prices, awards, menu items, or facts "
    "not present in the input. Keep messages short and human."
)

def clean_json_response(text):
    """
    Strips markdown code blocks from the response text.
    """
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()

def call_openrouter(messages: list):
    """
    Helper to call OpenRouter API.
    """
    headers = {
        "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:8500", # Required by OpenRouter
        "X-Title": "LeadHunter AI"
    }
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "max_tokens": 1000,
        "response_format": {"type": "json_object"} if "JSON" in str(messages[-1]) else None
    }

    with httpx.Client(timeout=30.0) as client:
        response = client.post(OPENROUTER_API_URL, headers=headers, json=payload)
        if response.status_code != 200:
            raise Exception(f"OpenRouter API Error {response.status_code}: {response.text}")
        return response.json()['choices'][0]['message']['content']

def generate_personalized_messages(lead: Lead):
    """
    Uses OpenRouter (Gemini Flash) to generate a cold email and WhatsApp message.
    """
    if not config.OPENROUTER_API_KEY:
        logger.error("OPENROUTER_API_KEY is not configured in .env")
        return None, None, None

    # Determine website hook based on status
    ws_status = lead.website_status or "UNKNOWN"
    if ws_status == "NO_WEBSITE":
        web_hook = "The business currently has no website. Focus on the opportunity to establish an online presence."
    elif ws_status == "BROKEN_WEBSITE":
        web_hook = "I noticed their website seems to be down or broken. Mention this gently."
    elif ws_status == "SOCIAL_ONLY":
        web_hook = "I see they are active on social media (Instagram/Facebook). Mention that a dedicated website could help customers find them faster."
    else:
        web_hook = "They have a website, but we are offering a modern upgrade/audit."

    # Build input data
    rating = None
    reviews = None
    if lead.raw_data:
        try:
            data = json.loads(lead.raw_data)
            rating = data.get("rating")
            reviews = data.get("reviews")
        except json.JSONDecodeError:
            pass

    user_content = (
        f"Business Name: {lead.business_name}\n"
        f"City: {lead.city}\n"
        f"Category: {lead.category}\n"
        f"Phone: {lead.phone}\n"
        f"Website Status: {ws_status}\n"
        f"Rating: {rating}\n"
        f"Reviews: {reviews}\n"
        f"Instagram: {lead.instagram}\n"
        f"Facebook: {lead.facebook}\n"
        f"Context: {web_hook}\n\n"
        "Requirements:\n"
        "1. Email: Subject line (max 8 words), Body (max 120 words, professional Hindi-English mix is fine).\n"
        "2. WhatsApp: Max 80 words, casual but professional, ends with one clear question.\n"
        "3. Use {{DEMO_URL}} as a placeholder for the demo link.\n"
        "Format the response as JSON with keys 'email_subject', 'email_body', and 'whatsapp_message'."
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"{user_content}\n\nReturn JSON only."}
    ]

    try:
        response_text = error_handler.retry_with_backoff(lambda: call_openrouter(messages), lead.lead_id)
        if not response_text:
            return None, None, None

        cleaned_text = clean_json_response(response_text)
        data = json.loads(cleaned_text)
        return data.get('email_subject'), data.get('email_body'), data.get('whatsapp_message')

    except Exception as e:
        logger.error(f"OpenRouter API error for {lead.business_name}: {e}")
        return None, None, None

def generate_followup_message(lead: Lead, followup_num: int):
    """
    Generates a follow-up WhatsApp message using OpenRouter.
    """
    if not config.OPENROUTER_API_KEY:
        logger.error("OPENROUTER_API_KEY is not configured in .env")
        return None

    user_content = (
        f"Business Name: {lead.business_name}\n"
        f"Category: {lead.category}\n"
        f"Previous Message: {lead.whatsapp_message}\n"
        f"Follow-up Number: {followup_num}\n\n"
        "Requirements:\n"
        "1. Generate a short follow-up WhatsApp message (max 60 words).\n"
        "2. Reference that this is a follow-up to a previous message.\n"
        "3. Do NOT repeat the original pitch. Add new value, a new question, or a gentle nudge.\n"
        "4. Keep it professional, low-pressure, and human.\n"
        "5. Use {{DEMO_URL}} as a placeholder for the demo link."
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content}
    ]

    try:
        return error_handler.retry_with_backoff(lambda: call_openrouter(messages), f"{lead.lead_id}_f{followup_num}")
    except Exception as e:
        logger.error(f"OpenRouter API error for follow-up {followup_num} of {lead.business_name}: {e}")
        return None

def personalize_qualified_leads():
    """
    Processes every lead with status QUALIFIED (HOT or WARM).
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE status = 'QUALIFIED'")
        rows = cursor.fetchall()

    processed_count = 0
    for row in rows:
        lead = Lead(
            lead_id=row[0], business_name=row[1], category=row[2], city=row[3], phone=row[4],
            address=row[5], website_url=row[6], website_status=row[7], email=row[8],
            instagram=row[9], facebook=row[10], lead_score=row[11], lead_tier=row[12],
            qualification_reason=row[13], demo_url=row[14], demo_status=row[15],
            email_message=row[16], whatsapp_message=row[17], approval_status=row[18],
            email_status=row[19], whatsapp_status=row[20], source_url=row[21],
            raw_data=row[22], status=LeadStatus(row[23]), created_at=row[24],
            updated_at=row[25], error_log=row[26], quality_score=row[27]
        )

        if lead.lead_tier not in ("HOT", "WARM"):
            continue

        logger.info(f"Generating messages for {lead.business_name} ({lead.lead_tier})...")
        email_sub, email_body, wa_msg = generate_personalized_messages(lead)

        if email_sub and email_body and wa_msg:
            full_email = f"Subject: {email_sub}\n\n{email_body}"
            lead.email_message = full_email
            lead.whatsapp_message = wa_msg
            lead.status = LeadStatus.PERSONALIZED

            save_lead(lead)
            processed_count += 1
            logger.info(f"Successfully personalized {lead.business_name}")
        else:
            logger.warning(f"Failed to generate messages for {lead.business_name}")

        time.sleep(0.5)

    logger.info(f"Completed personalization for {processed_count} leads.")
    return processed_count
