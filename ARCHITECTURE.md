# LeadHunter AI — System Architecture

## 1. High-Level Overview

LeadHunter AI is architected as a **multi-tenant, workspace-isolated B2B SaaS platform** with a strict **Human-in-the-Loop Approval Gate** separating AI-generated outreach drafts from actual outbound delivery.

```mermaid
flowchart TB
    subgraph Client["Frontend Layer"]
        NEXT["Next.js + React + TS + Tailwind\n(frontend/)"]
        SPA["Built-in SaaS Workspace SPA\n(frontend.html served by FastAPI)"]
    end

    subgraph API["FastAPI Backend (/api/v1)"]
        AUTH["Auth & RBAC\nJWT + Bcrypt + Workspace Guard"]
        DISC["Discovery Service\nSerpAPI + Dedupe + Cache"]
        CRM["Leads & CRM Service\nNotes, Tags, Activities, Export"]
        AI["AI Intelligence & Scoring\nOpenRouter + Website Audit"]
        CAMP["Campaigns & Outreach\nHuman Approval Gate"]
        INT["Integrations & Webhooks\nEmail SMTP/API + WhatsApp Cloud"]
        ANA["Analytics & Audit Logs"]
    end

    subgraph Workers["Async Processing"]
        CEL["Celery Worker\nDiscovery, AI, Sends, Follow-ups"]
        BEAT["Celery Beat\nPeriodic Follow-up & Cleanup"]
    end

    subgraph Data["Data & State"]
        PG[(PostgreSQL\nSQLite fallback for dev/test)]
        REDIS[(Redis\nBroker, Cache, Rate Limits)]
    end

    NEXT --> API
    SPA --> API
    API --> PG
    API --> REDIS
    API --> CEL
    BEAT --> REDIS
    REDIS --> CEL
    CEL --> PG
    DISC --> SERP[SerpAPI]
    AI --> OR[OpenRouter API]
    INT --> SMTP[Email Provider / SMTP]
    INT --> WA[WhatsApp Business Cloud API]
```

---

## 2. Multi-Tenant Data Isolation & RBAC

Every tenant-scoped entity carries a non-null `workspace_id` foreign key indexed for fast isolation queries. Every authenticated API request resolves:

1. `current_user` from the signed JWT access token.
2. `active_workspace` from the `X-Workspace-ID` header (or user's default workspace membership).
3. `WorkspaceMembership` verifying the user belongs to that workspace and holds the required role.

### Roles (Highest → Lowest Privilege)

1. `super_admin` — Global platform administration across workspaces.
2. `workspace_owner` — Full ownership of a workspace, billing/deletion, team & integrations.
3. `admin` — Manage team members, scoring weights, integrations, campaigns, approvals.
4. `manager` — Manage leads, campaigns, approvals, follow-ups, analytics.
5. `sales_rep` — Discover/manage assigned leads, generate drafts, submit for approval.

---

## 3. Database Schema (SQLAlchemy 2.0 + Alembic)

Required entities implemented in `backend/db/models.py`:

| Table | Responsibility |
| --- | --- |
| `users` | Auth identity, hashed password, email verification, reset tokens, super-admin flag |
| `workspaces` | Tenant boundary, slug, timezone, configurable scoring weights JSON, retention policy |
| `workspace_memberships` | User ↔ Workspace ↔ Role mapping with unique constraint |
| `leads` | Core B2B prospect record, normalized fields, status, tier, score, owner, custom fields |
| `lead_contacts` | Verified contacts (name, role, email, phone, opt-in status) per lead |
| `lead_notes` | CRM internal notes linked to lead & author |
| `lead_analyses` | Structured AI Business Intelligence findings + verifiable website audit signals |
| `lead_scores` | Explainable 0–100 score breakdown, factor weights, tier, suggested next action |
| `discovery_jobs` | Async/tracked search job records, parameters, counts, errors |
| `campaigns` | Outreach campaign settings, channels, schedule rules, status |
| `campaign_leads` | Junction table linking campaigns ↔ leads with per-campaign state |
| `outreach_messages` | Unified Email/WhatsApp message records (draft, pending_approval, approved, rejected, sent, failed) with idempotency keys |
| `message_templates` | Reusable Email/WhatsApp templates (including Meta-approved template names & vars) |
| `followups` | Scheduled follow-up steps with timezone, retry count, idempotency key, status |
| `activities` | Full CRM activity timeline per lead & workspace |
| `integrations` | Workspace-scoped provider configs (OpenRouter, SerpAPI, SMTP/Email, WhatsApp Cloud) |
| `api_credentials` | Encrypted/masked secret storage (never returned raw to clients) |
| `notifications` | In-app notifications for approvals, replies, job completions, failures |
| `audit_logs` | Immutable security & compliance audit trail |
| `suppression_records` | Global/workspace opt-out, unsubscribe, bounce, Do-Not-Contact list |

---

## 4. Mandatory Human Approval Gate

Outbound delivery (`POST /api/v1/outreach/send/{id}` or Celery send worker) enforces three hard invariants inside a database transaction:

1. **Approval Check:** `message.approval_status == "approved"` and `message.approved_by` is set. Drafts, rejected, or pending messages return `409 Conflict` / are skipped.
2. **Suppression Check:** Lead email/phone is checked against `suppression_records` and `lead.status != "do_not_contact"`.
3. **Idempotency Check:** `message.idempotency_key` prevents duplicate sends on retries.

By default, `DRY_RUN=true` records delivery as `dry_run_sent` without contacting external email or WhatsApp servers.

---

## 5. Website Auditing & AI Integrity Principles

- **Measured vs AI-Inferred:** `lead_analyses` separates `verified_signals` (actual HTTP status, HTTPS presence, `<title>`, `<meta name="viewport">`, meta description, detected social links, response time in ms) from `ai_findings` (business overview, weaknesses, opportunities, recommended services, confidence score).
- **SSRF Protection:** The website auditor validates URLs (`http`/`https` only) and refuses connections to loopback, private RFC1918, link-local, or cloud metadata IPs.
- **No Fabricated Data:** If a business has no verifiable email or website, fields stay `null` rather than being invented.

---

## 6. Directory Layout

```text
LeadHunter-AI/
├── backend/
│   ├── main.py              # FastAPI app factory, CORS, security headers, health, SPA route
│   ├── config.py            # Pydantic Settings (env-driven)
│   ├── security.py          # Bcrypt hashing, JWT, Fernet encryption, HMAC webhook verify
│   ├── celery_app.py        # Celery + Redis configuration & Beat schedule
│   ├── tasks.py             # Async tasks (discovery, analyze, send, follow-ups)
│   ├── db/
│   │   ├── session.py       # SQLAlchemy engine, pool, SessionLocal, get_db
│   │   └── models.py        # All 20 relational ORM models
│   ├── deps/
│   │   └── auth.py          # Auth, workspace isolation, RBAC FastAPI dependencies
│   ├── services/
│   │   ├── audit.py         # Audit logging + notifications helper
│   │   ├── discovery.py     # SerpAPI search, normalization, deduplication
│   │   ├── website_audit.py # SSRF-safe HTTP/HTML analyzer
│   │   ├── intelligence.py  # OpenRouter AI business intelligence & outreach gen
│   │   ├── scoring.py       # Configurable explainable 0–100 lead scorer
│   │   ├── outreach.py      # Approval gate, suppression check, Email/WhatsApp adapters
│   │   └── export.py        # CSV & Excel-compatible export builders
│   └── api/v1/
│       ├── router.py        # Master v1 API router
│       ├── auth.py          # Register, login, logout, me, forgot/reset, verify
│       ├── workspaces.py    # Workspaces, members, roles, scoring weights, GDPR export/delete
│       ├── discovery.py     # Search & job tracking
│       ├── leads.py         # CRM CRUD, notes, contacts, activities, bulk actions, export
│       ├── ai.py            # Analyze, score, generate outreach
│       ├── campaigns.py     # Campaign CRUD, pause/resume/stop/duplicate, lead assignment
│       ├── outreach.py      # Messages, edit, approve, reject, send, templates
│       ├── followups.py     # Follow-up sequences, schedule, pause/resume/cancel
│       ├── integrations.py  # Provider configs, suppression list, WhatsApp webhook
│       ├── analytics.py     # Overview KPIs, trends, sources, industries, campaigns, audit logs
│       └── notifications.py # In-app notifications
├── alembic/                 # Alembic migration environment & initial revision
├── frontend/                # Next.js 14 + React + TypeScript + Tailwind SaaS app
├── frontend.html            # Full live dark-industrial SaaS SPA served by FastAPI
├── tests/                   # Isolated Pytest test suite for SaaS backend & APIs
├── ai/, approval/, demo/, discovery/, followup/, outreach/, processing/, utils/
│                            # Preserved & stabilized legacy CLI pipeline modules
├── Dockerfile
├── docker-compose.yml
├── .github/workflows/ci.yml
├── alembic.ini
├── requirements.txt
└── .env.example
```
