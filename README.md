# LeadHunter AI v2.0 — Autonomous Lead Generation & Intelligent Outreach SaaS

> Discover verified B2B prospects. Analyze online presence with transparency. Score explainably. Reach out only after human approval.

LeadHunter AI has been upgraded from a single-user CLI prototype into a **multi-tenant, workspace-isolated SaaS platform** built with **FastAPI**, **SQLAlchemy 2.0**, **PostgreSQL/SQLite**, **Celery + Redis**, **OpenRouter AI**, and a modern **dark-industrial SaaS dashboard** (built-in live SPA + Next.js App Router scaffold).

---

## Key Features

- **Multi-Tenant Auth & RBAC:** JWT authentication, bcrypt hashing, email verification & password reset tokens, 5-role hierarchy (`super_admin`, `workspace_owner`, `admin`, `manager`, `sales_rep`), and strict `X-Workspace-ID` data isolation.
- **Lead Discovery:** SerpAPI Google Maps integration with normalization, workspace deduplication, website filtering, and tracked discovery jobs.
- **Verified Website Audit & AI Intelligence:** SSRF-safe HTTP/HTML auditing clearly separated from OpenRouter AI insights (never fabricates metrics, emails, or rankings).
- **Explainable 0–100 Lead Scoring:** Workspace-configurable scoring weights producing HOT (80–100), WARM (50–79), and COLD (0–49) tiers with per-factor breakdowns.
- **Mandatory Human Approval Gate:** Outbound Email and WhatsApp sends return `409 Conflict` until explicitly approved. Editing any message resets approval.
- **CRM & Campaigns:** Full lead profiles, notes, contacts, activities, bulk actions, CSV/Excel export, campaign management, and real database-backed analytics.
- **Follow-ups & Compliance:** Celery + Redis scheduled follow-ups, suppression/opt-out lists, WhatsApp Cloud API webhook verification (HMAC-SHA256), and immutable audit logs.

---

## Documentation Index

- [PROJECT_AUDIT.md](PROJECT_AUDIT.md) — Complete audit of the original codebase, bugs, and security findings.
- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture, 20-entity DB schema, RBAC, and approval invariants.
- [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) — Staged upgrade tracker.
- [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) — Local Docker, Render, Vercel, PostgreSQL, and Redis deployment instructions.

---

## Quick Start (SaaS Backend + Built-in Dashboard)

```bash
pip install -r requirements.txt
copy .env.example .env       # Windows (use cp on macOS/Linux)
uvicorn backend.main:app --reload --port 8000
```

- Dashboard: `http://127.0.0.1:8000/`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

## Quick Start (Full Stack with Docker Compose)

```bash
docker compose up --build
```

Runs PostgreSQL 16, Redis 7, FastAPI backend, Celery worker, Celery Beat, and Next.js frontend (`http://localhost:3000`).

## Legacy CLI Pipeline (Preserved)

The original CLI orchestrator remains available and stabilized:

```bash
python main.py --city "Delhi" --type "dentists" --max 10
```

---

## Automated Tests

```bash
pytest tests/ test_personalizer.py -q
python -m compileall -q backend ai approval app_logging demo discovery followup outreach processing utils main.py config.py database.py models.py
```

---

## External Credentials Required for Live Services

The platform defaults to `DRY_RUN=true` and safe deterministic fallbacks when optional provider keys are absent. To enable live external features, add these to `.env` (never commit `.env`):

- `SERPAPI_KEY` — Live Google Maps lead discovery
- `OPENROUTER_API_KEY` — Live LLM intelligence & outreach drafting
- `SENDER_EMAIL` & `GMAIL_APP_PASSWORD` — Live SMTP email delivery
- `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET` — Official Meta WhatsApp Business Cloud API

## License

MIT License — see [LICENSE](LICENSE).
