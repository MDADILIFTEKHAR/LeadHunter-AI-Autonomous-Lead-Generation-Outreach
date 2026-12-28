import csv
import io
from typing import Iterable, List

from backend.db.models import Lead

CSV_HEADERS = [
    "id", "business_name", "category", "industry", "country", "state", "city",
    "address", "phone", "email", "website_url", "website_status",
    "rating", "review_count", "status", "lead_score", "lead_tier", "source",
    "created_at",
]


def leads_to_csv(leads: Iterable[Lead]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADERS)
    for l in leads:
        writer.writerow([
            l.id, l.business_name, l.category, l.industry, l.country, l.state, l.city,
            l.address, l.phone, l.email or "", l.website_url or "", l.website_status,
            l.rating if l.rating is not None else "",
            l.review_count if l.review_count is not None else "",
            l.status, l.lead_score, l.lead_tier, l.source,
            l.created_at.isoformat() if l.created_at else "",
        ])
    return buf.getvalue()


def leads_to_xlsx_bytes(leads: List[Lead]) -> tuple[bytes, str]:
    """
    Returns (bytes, media_type). Uses openpyxl when available; falls back to CSV bytes.
    """
    try:
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.title = "Leads"
        ws.append(CSV_HEADERS)
        for l in leads:
            ws.append([
                l.id, l.business_name, l.category, l.industry, l.country, l.state, l.city,
                l.address, l.phone, l.email or "", l.website_url or "", l.website_status,
                l.rating, l.review_count, l.status, l.lead_score, l.lead_tier, l.source,
                l.created_at.isoformat() if l.created_at else "",
            ])
        out = io.BytesIO()
        wb.save(out)
        return (
            out.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    except ImportError:
        return leads_to_csv(leads).encode("utf-8"), "text/csv"
