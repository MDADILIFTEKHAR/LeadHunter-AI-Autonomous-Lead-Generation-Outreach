from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from urllib.parse import quote_plus
import json
import sys
import os

# Add the root directory to sys.path to allow imports from the project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import get_connection
from database import init_db
from config import config
from discovery.serpapi_search import discover_leads
import sqlite3

app = FastAPI()
templates = Jinja2Templates(directory="demo/templates")
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DiscoveryRequest(BaseModel):
    address: str = Field(min_length=2, max_length=160)
    niche: str = Field(min_length=2, max_length=80)
    max_leads: int = Field(default=10, ge=1, le=100)


def serialize_lead(row):
    raw_data = {}
    if row[22]:
        try:
            raw_data = json.loads(row[22])
        except json.JSONDecodeError:
            pass

    address = row[5] or row[3] or ""
    return {
        "lead_id": row[0],
        "business_name": row[1],
        "category": row[2],
        "city": row[3],
        "phone": row[4],
        "address": address,
        "website_url": row[6],
        "website_status": row[7],
        "email": row[8],
        "lead_score": row[11],
        "lead_tier": row[12],
        "demo_url": row[14],
        "status": row[23],
        "rating": raw_data.get("rating"),
        "reviews": raw_data.get("reviews"),
        "source_url": row[21],
        "maps_url": f"https://www.google.com/maps/search/?api=1&query={quote_plus(f'{row[1]} {address}')}" ,
        "source_name": "Google Maps via SerpAPI",
        "listing_quality": "Address and phone found" if row[4] and row[5] else "Needs review",
        "contact_note": "Business listing contact; verify the person before outreach"
    }


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return FileResponse(os.path.join(ROOT_DIR, "frontend.html"))


@app.get("/api/leads")
async def list_leads(limit: int = 50):
    init_db()
    limit = max(1, min(limit, 100))
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM leads ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return {"leads": [serialize_lead(row) for row in rows]}


@app.get("/api/stats")
async def pipeline_stats():
    init_db()
    with get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        hot = conn.execute("SELECT COUNT(*) FROM leads WHERE lead_tier = 'HOT'").fetchone()[0]
        warm = conn.execute("SELECT COUNT(*) FROM leads WHERE lead_tier = 'WARM'").fetchone()[0]
        qualified = conn.execute("SELECT COUNT(*) FROM leads WHERE status = 'QUALIFIED'").fetchone()[0]
    return {"total": total, "hot": hot, "warm": warm, "qualified": qualified}


@app.post("/api/discover")
async def run_discovery(payload: DiscoveryRequest):
    init_db()
    if not config.SERPAPI_KEY:
        raise HTTPException(
            status_code=503,
            detail="SERPAPI_KEY is not configured. Add it to .env and restart the server."
        )
    leads = discover_leads(
        payload.address.strip(),
        payload.niche.strip(),
        payload.max_leads,
        include_existing=True,
    )
    return {
        "count": len(leads),
        "leads": [
            serialize_lead(row)
            for row in _rows_for_leads(leads)
        ]
    }


def _rows_for_leads(leads):
    if not leads:
        return []
    lead_ids = [lead.lead_id for lead in leads]
    placeholders = ",".join("?" for _ in lead_ids)
    with get_connection() as conn:
        return conn.execute(
            f"SELECT * FROM leads WHERE lead_id IN ({placeholders}) ORDER BY created_at DESC",
            lead_ids,
        ).fetchall()

@app.get("/preview/{slug}", response_class=HTMLResponse)
async def get_preview(request: Request, slug: str):
    # In a real app, we'd have a slug -> lead_id mapping table.
    # For this demo, we'll search by the calculated slug logic in reverse or search the DB.
    # To keep it simple and robust for this project, we'll search for a lead
    # whose business_name and city match the slug components.

    # Re-implementing slug logic for lookup
    # We can't easily reverse a slug, so we'll just scan the leads.
    with get_connection() as conn:
        cursor = conn.cursor()
        # This is a naive search. In production, we'd use a 'slug' column in the DB.
        cursor.execute("SELECT business_name, city, category, phone, address, raw_data FROM leads")
        leads = cursor.fetchall()

    for lead in leads:
        import re
        name, city = lead[0], lead[1]
        combined = f"{name} {city}".lower()
        combined = re.sub(r'[^a-z0-9\s]', '', combined)
        generated_slug = re.sub(r'\s+', '-', combined).strip('-')

        if generated_slug == slug:
            import json
            raw_data = json.loads(lead[5]) if lead[5] else {}

            return templates.TemplateResponse("preview.html", {
                "request": request,
                "business_name": lead[0],
                "city": lead[1],
                "category": lead[2],
                "phone": lead[3],
                "address": lead[4],
                "rating": raw_data.get("rating", "N/A")
            })

    raise HTTPException(status_code=404, detail="Demo page not found")

if __name__ == "__main__":
    import uvicorn
    print("Starting Demo Server on http://127.0.0.1:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000)
