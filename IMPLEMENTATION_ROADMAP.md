# LeadHunter AI — Implementation Roadmap

| Stage | Scope | Key Deliverables | Status |
| --- | --- | --- | --- |
| 1 | Complete Codebase Audit | Inspect all files, run baseline tests, catalog bugs & security issues, write `PROJECT_AUDIT.md` | Done |
| 2 | Architecture & Roadmap | `ARCHITECTURE.md`, `IMPLEMENTATION_ROADMAP.md`, `DEPLOYMENT_GUIDE.md` | Done |
| 3 | Stabilize Legacy Code | Remove `ai/personalizer.py\``, fix `test_personalizer.py` for OpenRouter, fix `lead_scorer.py` cap, fix TLS verify & sender status updates, update `requirements.txt` & `.env.example` | Next |
| 4 | Backend & Database Core | SQLAlchemy 2.0 ORM (20 entities), Alembic config, PostgreSQL/SQLite session, Pydantic settings, security utilities (bcrypt, JWT, Fernet, HMAC) | Planned |
| 5 | Auth, Workspaces & RBAC | Register, login, logout, password reset, email verification tokens, 5-role RBAC, strict workspace isolation | Planned |
| 6 | Discovery & CRM | SerpAPI discovery jobs, deduplication, SSRF-safe website audit, leads CRUD, notes, contacts, activities, bulk actions, CSV/Excel export | Planned |
| 7 | AI Intelligence & Scoring | OpenRouter integration with structured JSON validation, configurable 0–100 explainable scoring engine, personalized outreach generation | Planned |
| 8 | Outreach, Campaigns & Follow-ups | Campaigns CRUD, message templates, mandatory human approval gate, dry-run/live SMTP & WhatsApp Cloud adapters, webhook verification, suppression list, follow-up engine | Planned |
| 9 | Analytics, Notifications & Audit | Real DB-backed KPIs, trends, industry/source/campaign breakdowns, notifications, audit log viewer | Planned |
| 10 | Background Tasks & DevOps | Celery + Redis app/beat schedule, `Dockerfile`, `docker-compose.yml`, `.dockerignore`, GitHub Actions CI | Planned |
| 11 | Professional SaaS Frontend | Next.js + TypeScript + Tailwind SaaS scaffold (`frontend/`) + upgraded dark-industrial live dashboard SPA (`frontend.html`) wired to `/api/v1` | Planned |
| 12 | Automated Testing | Pytest suite covering auth, isolation, RBAC, discovery, AI, scoring, approval gate, outreach, campaigns, follow-ups, webhooks, analytics | Planned |
| 13 | Documentation & Final Delivery | Updated `README.md`, verified test results, clear summary of credentials needed for live external services | Planned |
