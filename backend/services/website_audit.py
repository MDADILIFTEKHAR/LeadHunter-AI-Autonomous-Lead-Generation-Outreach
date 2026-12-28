import re
import time
from typing import Any, Dict
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from backend.security import is_safe_public_url

SOCIAL_DOMAINS = {
    "facebook.com", "instagram.com", "twitter.com", "x.com",
    "linkedin.com", "youtube.com", "whatsapp.com", "zomato.com", "swiggy.com",
}
DIRECTORY_DOMAINS = {
    "justdial.com", "indiamart.com", "sulekha.com", "yellowpages.com",
    "tripadvisor.com", "glassdoor.com",
}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def classify_website_url(url: str | None) -> str:
    if not url or not url.strip():
        return "no_website"
    u = url.strip()
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    domain = (urlparse(u).hostname or "").lower()
    if any(d in domain for d in SOCIAL_DOMAINS):
        return "social_only"
    if any(d in domain for d in DIRECTORY_DOMAINS):
        return "directory_only"
    return "potential_valid"


def audit_website(url: str | None) -> Dict[str, Any]:
    """
    Performs an SSRF-safe, verifiable HTTP/HTML check on a business website.
    Only reports signals that were genuinely observed/measured.
    """
    classification = classify_website_url(url)
    base: Dict[str, Any] = {
        "url_checked": url,
        "classification": classification,
        "reachable": False,
        "http_status": None,
        "response_time_ms": None,
        "uses_https": False,
        "title": None,
        "has_meta_description": False,
        "has_viewport_meta": False,
        "has_h1": False,
        "social_links_found": [],
        "emails_found": [],
        "error": None,
    }

    if classification != "potential_valid" or not url:
        return base

    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target

    base["url_checked"] = target
    base["uses_https"] = target.startswith("https://")

    if not is_safe_public_url(target):
        base["error"] = "URL blocked by SSRF safety policy."
        base["classification"] = "blocked"
        return base

    start = time.perf_counter()
    try:
        current_url = target
        resp = None
        with httpx.Client(timeout=8.0, follow_redirects=False, verify=True) as client:
            for _hop in range(5):
                if not is_safe_public_url(current_url):
                    base["error"] = "Redirect target blocked by SSRF safety policy."
                    base["classification"] = "blocked"
                    return base
                resp = client.get(current_url, headers={"User-Agent": "LeadHunterAI-AuditBot/1.0"})
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location")
                    if not location:
                        break
                    current_url = urljoin(current_url, location)
                    continue
                break
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)

        if resp is None:
            base["classification"] = "broken_website"
            base["error"] = "No HTTP response received."
            return base

        base["http_status"] = resp.status_code
        base["response_time_ms"] = elapsed_ms
        base["uses_https"] = str(resp.url).startswith("https://")
        base["reachable"] = 200 <= resp.status_code < 400

        if not base["reachable"]:
            base["classification"] = "broken_website"
            return base

        soup = BeautifulSoup(resp.text[:200_000], "html.parser")
        base["title"] = soup.title.get_text(strip=True)[:180] if soup.title else None
        base["has_meta_description"] = bool(
            soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        )
        base["has_viewport_meta"] = bool(
            soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
        )
        base["has_h1"] = bool(soup.find("h1"))

        social_links = set()
        for a in soup.find_all("a", href=True):
            href = a["href"]
            host = (urlparse(href).hostname or "").lower()
            if any(d in host for d in SOCIAL_DOMAINS):
                social_links.add(href[:300])
        base["social_links_found"] = sorted(social_links)[:10]

        found_emails = set()
        for m in EMAIL_RE.findall(resp.text[:100_000]):
            low = m.lower()
            if not low.endswith((".png", ".jpg", ".jpeg", ".svg", ".webp", ".gif")):
                found_emails.add(low)
        base["emails_found"] = sorted(found_emails)[:5]

        base["classification"] = "valid_website"
        return base
    except httpx.TimeoutException:
        base["classification"] = "broken_website"
        base["error"] = "Request timed out."
        return base
    except Exception as exc:
        base["classification"] = "broken_website"
        base["error"] = str(exc)[:240]
        return base
