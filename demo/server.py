from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
import sys
import os

# Add the root directory to sys.path to allow imports from the project root
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import get_connection
import sqlite3

app = FastAPI()
templates = Jinja2Templates(directory="demo/templates")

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
