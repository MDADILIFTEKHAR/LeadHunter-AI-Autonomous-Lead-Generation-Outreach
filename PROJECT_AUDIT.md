# LeadHunter AI — Complete Codebase Audit

**Audit Date:** 2026-12-28  
**Repository:** `LeadHunter-AI-Autonomous-Lead-Generation-Outreach`  
**Runtime Checked:** Python 3.13.7, Node v22.24.0, npm 10.9.9

---

## 1. Executive Summary

LeadHunter AI is currently a functional **single-user CLI prototype** with a lightweight FastAPI preview/discovery server (`demo/server.py`) and a single static HTML page (`frontend.html`). It uses local SQLite (`leadhunter.db`), raw `sqlite3` SQL queries, and synchronous blocking execution.

While the core pipeline design (Discovery → Normalize/Deduplicate → Website Check → Score → AI Personalize → Demo URL → Human Approval → Outreach → Follow-up) is sound and enforces a good dry-run + human-approval philosophy, it is **not yet a multi-tenant SaaS platform**. It lacks authentication, workspace isolation, RBAC, PostgreSQL/ORM/migrations, background queues, campaign entities, CRM timelines, analytics APIs, webhook verification, and automated CI.

---

## 2. Folder & File Inventory

| Path | Purpose | Status |
| --- | --- | --- |
| `main.py` | CLI orchestrator running steps 1–10 synchronously | Working (single-user) |
| `config.py` | Loads `.env` settings into `Config` singleton | Working, lacks validation/secret checks |
| `database.py` | Raw `sqlite3` CRUD for `leads` table | Working, fragile tuple indexing, no pooling/ORM |
| `models.py` | `Lead` dataclass & `LeadStatus` enum | Working, missing SaaS entities |
| `migrate_db.py` | Manual `ALTER TABLE` script | Minimal, no versioned migrations |
| `discovery/serpapi_search.py` | SerpAPI Google Maps local search | Working when `SERPAPI_KEY` set; no pagination/caching |
| `processing/normalize.py` | Regex normalizers for name/phone/url/address | Working (India `+91` focused) |
| `processing/deduplicate.py` | Compares candidates against full `leads` table | O(N) full scan per lead; SQLite lock risk |
| `processing/website_checker.py` | Classifies URLs, secondary SerpAPI search, HTTP fetch | Uses `verify=False` (TLS security issue) |
| `processing/lead_scorer.py` | Heuristic scoring (0–100+, not capped) | Working, hard-coded weights, no explainable breakdown table |
| `ai/personalizer.py` | OpenRouter chat completions (`~google/gemini-flash-latest`) | Working, model hardcoded, no Pydantic validation |
| `ai/personalizer.py\`` | Stray backup/typo file with backtick in filename | **Garbage duplicate — should be removed** |
| `approval/approval_queue.py` | SQLite `approvals` table & queueing logic | Working, missing workspace/user tracking |
| `approval/approval_viewer.py` | Terminal CLI approval session | Working, not exposed over REST API |
| `outreach/email_sender.py` | Gmail SMTP SSL sender with dry-run gate | Working, blocks with `time.sleep(3)` |
| `outreach/whatsapp_sender.py` | Meta Graph API v17.0 sender | Hardcoded v17.0, free-form text (no template support), no webhook |
| `outreach/rate_limiter.py` | In-memory timestamp list limiter | Lost on restart; not shared across workers |
| `followup/followup_engine.py` | Checks `SENT` leads due for follow-up | Bug: never sets `status = SENT` in senders; no idempotency |
| `demo/server.py` | FastAPI server serving `frontend.html`, `/api/leads`, `/api/stats`, `/api/discover`, `/preview/{slug}` | No auth, no CORS policy, linear scan for `/preview/{slug}` |
| `demo/url_generator.py` | Generates `http://127.0.0.1:8000/preview/{slug}` | Hardcoded localhost base URL |
| `app_logging/sheets_logger.py` | Optional Google Sheets sync | Working if credentials exist |
| `utils/error_handler.py` | Error classification + retry backoff | Uses `time.sleep(60)` for 429; uses `print()` |
| `utils/logger.py` | Root logger writing to stdout + `app.log` | No log rotation; no structured JSON logging |
| `frontend.html` | Single-page discovery + Google Maps embed UI | Only covers discovery & list; no auth/CRM/AI/campaigns/analytics |
| `app.html` / `adil.html` | Unrelated/standalone HTML guide documents | Legacy reference files, preserved untouched |
| `sukracollabs-automation/` | Standalone example scripts using mock lists & JSON DB | Legacy scripts, not connected to main app |
| `test_*.py` (9 files) | Script-style tests (mutate `leadhunter.db` in CWD) | 1 failure (`test_personalizer.py`); not isolated |

---

## 3. Baseline Test Execution

Command executed: `python -m pytest -q`

- **Result:** `1 failed, 7 passed in 16.73s`
- **Failure:** `test_personalizer.py::test` — `AttributeError: <module 'ai.personalizer'> does not have the attribute 'Anthropic'`.
  - Root cause: `ai/personalizer.py` was migrated from Anthropic SDK to OpenRouter HTTP calls, but `test_personalizer.py` still mocks `ai.personalizer.Anthropic`.
- **Test quality issues:**
  - Tests delete and overwrite `leadhunter.db` in the repository root rather than using isolated temp databases or fixtures.
  - `test_website.py` and `test_discovery.py` attempt live network calls instead of mocking HTTP/SerpAPI.
  - Zero API endpoint tests, zero auth/RBAC tests, zero workspace isolation tests.
  - `python -m compileall -q ...` succeeded with exit code 0.

---

## 4. Critical Bugs Identified

1. **Broken `test_personalizer.py`:** Patches removed `Anthropic` attribute and sets unused `config.ANTHROPIC_API_KEY`.
2. **Stray duplicate file:** `ai/personalizer.py\`` sits alongside `ai/personalizer.py`.
3. **Broken follow-up lifecycle:** `outreach/email_sender.py` and `outreach/whatsapp_sender.py` update `email_status`/`whatsapp_status` to `SENT`, but never update `lead.status = LeadStatus.SENT` or `last_contacted_at`, so `followup_engine.py` skips them.
4. **Hardcoded `demo/url_generator.py` base URL:** `DEMO_BASE_URL = "http://127.0.0.1:8000/preview"` fails in production.
5. **Fragile positional tuple mapping:** Every module unpacks SQLite rows as `row[0] ... row[27]`, silently dropping `followup_count` (`row[28]`) and `last_contacted_at` (`row[29]`) in `main.py`, `personalizer.py`, `lead_scorer.py`, `website_checker.py`, `approval_viewer.py`, `email_sender.py`, `whatsapp_sender.py`, and `url_generator.py`.
6. **Score not capped:** `lead_scorer.py` can return scores > 100 depending on signals.
7. **Unused dependency:** `anthropic` is still listed in `requirements.txt` even though OpenRouter is used.
8. **Missing dependencies in `requirements.txt`:** `sqlalchemy`, `alembic`, `psycopg2-binary`, `redis`, `celery`, `python-jose`/`pyjwt`, `bcrypt`, `pytest`, `openpyxl`, etc.
9. **Wrong `OPENROUTER_API_URL` model slug:** `~google/gemini-flash-latest` should be configurable via environment variable with a valid OpenRouter default (e.g., `google/gemini-2.0-flash-001`).
10. **In-memory `RateLimiter`:** Resets on every restart and cannot coordinate across processes.
11. **`verify=False` in `httpx.Client`:** Disables TLS certificate verification in `processing/website_checker.py`.

---

## 5. Security Vulnerabilities Identified

| Severity | Finding | Location | Remediation |
| --- | --- | --- | --- |
| Critical | No authentication or authorization on FastAPI endpoints (`/api/leads`, `/api/discover`, `/api/stats`) | `demo/server.py` | Implement JWT auth, session handling, and RBAC dependencies |
| Critical | No multi-tenant workspace isolation | Entire DB layer | Add `workspace_id` FK and scoped queries on all private entities |
| High | TLS verification disabled (`verify=False`) | `processing/website_checker.py` | Enable TLS verification by default and catch SSL errors cleanly |
| High | No webhook signature verification (WhatsApp/Email events) | Missing | Implement HMAC-SHA256 `X-Hub-Signature-256` verification |
| High | No SSRF protection when fetching user/lead-supplied website URLs | `processing/website_checker.py` | Block private/loopback/link-local IP ranges and restrict schemes to `http`/`https` |
| High | No rate limiting on API endpoints | `demo/server.py` | Add sliding-window rate limiting middleware |
| Medium | Credentials/secrets not encrypted or masked in API responses | `config.py` / integrations | Mask secrets in responses; encrypt stored API credentials via Fernet/envelope key |
| Medium | No audit log for approvals, outreach sends, role changes, exports | Missing | Add `audit_logs` table and logging helper |
| Medium | No suppression/opt-out/unsubscribe list enforcement | `outreach/*` | Add `suppression_records` table checked before every outbound send |
| Low | Broad bare `except:` blocks swallowing errors | `outreach/email_sender.py`, `outreach/whatsapp_sender.py` | Catch specific exceptions and log context |

---

## 6. Upgrade Direction

The upgraded platform preserves every working concept from the existing repository (CLI pipeline compatibility, SerpAPI discovery, OpenRouter personalization, human approval gate, dry-run default, demo preview pages) while introducing:

- Modular FastAPI v1 backend (`backend/`) with SQLAlchemy 2.0 ORM supporting PostgreSQL in production and SQLite for local dev/testing.
- Alembic migrations setup.
- JWT authentication, password hashing (bcrypt), email verification / password reset token workflows, 5-role RBAC, and strict workspace isolation.
- Full relational SaaS schema (20+ entities).
- Explainable AI Business Intelligence & 0–100 configurable Lead Scoring engine.
- Mandatory Human Approval Gate for every outbound Email and WhatsApp message.
- Official WhatsApp Business Cloud API integration (templates + webhook verification).
- Campaign management, CRM profiles/notes/tags/activities/exports (CSV & Excel-compatible).
- Celery + Redis background task layer with idempotency keys.
- Production Docker + docker-compose + GitHub Actions CI.
- Modern dark-industrial SaaS UI (Next.js App Router + TypeScript + Tailwind under `frontend/`, plus a complete live SPA dashboard served directly by FastAPI at `/` so the platform runs cleanly in one command).
