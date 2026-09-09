import re

def normalize_business_name(name: str) -> str:
    if not name:
        return ""
    # lowercase
    name = name.lower()
    # Remove Ltd, Pvt, Pvt.Ltd, &
    # Use regex to replace only whole words or specific patterns
    name = re.sub(r'\b(ltd|pvt|pvt\.ltd)\b', '', name)
    name = name.replace('&', ' ')
    # strip whitespace
    return " ".join(name.split()).strip()

def normalize_phone(phone: str) -> str:
    if not phone:
        return ""
    # remove all non-digit characters
    digits = re.sub(r'\D', '', phone)
    # remove +91 prefix if exists
    if digits.startswith('91') and len(digits) > 10:
        digits = digits[2:]
    # keep last 10 digits
    return digits[-10:] if len(digits) >= 10 else digits

def normalize_website(url: str) -> str:
    if not url:
        return ""
    # lowercase
    url = url.lower()
    # remove http, https, www
    url = re.sub(r'^https?://', '', url)
    url = re.sub(r'^www\.', '', url)
    # remove trailing slash
    url = url.rstrip('/')
    return url

def normalize_address(address: str) -> str:
    if not address:
        return ""
    # lowercase and strip extra spaces
    return " ".join(address.lower().split()).strip()
