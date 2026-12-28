# LeadHunter AI — Production Deployment Guide

## 1. Prerequisites

- Docker & Docker Compose (for local full-stack or containerized hosting)
- Managed **PostgreSQL 15+** database
- Managed **Redis 7+** instance (for Celery broker, result backend, caching)
- API keys (never commit to Git):
  - `OPENROUTER_API_KEY` (AI intelligence & outreach personalization)
  - `SERPAPI_KEY` (Google Maps lead discovery)
  - Email provider credentials (`SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` or Gmail App Password)
  - Official Meta WhatsApp Cloud API (`WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`)

---

## 2. Environment Variables

Copy `.env.example` to `.env` and populate secrets:

```bash
cp .env.example .env
```

Generate strong secrets for production:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"   # JWT_SECRET_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # ENCRYPTION_KEY
```

Always start production verification with:

```env
DRY_RUN=true
ENVIRONMENT=production
```

Switch `DRY_RUN=false` only after verifying approval gates, sender reputation, unsubscribe links, and provider limits.

---

## 3. Local Development (Docker Compose)

```bash
docker compose up --build
```

Services started:
- `backend`: FastAPI API + built-in dashboard (`http://localhost:8000`, Swagger UI at `http://localhost:8000/docs`)
- `frontend`: Next.js SaaS dashboard (`http://localhost:3000`)
- `db`: PostgreSQL 16 (persistent volume)
- `redis`: Redis 7
- `celery_worker`: Async job processor
- `celery_beat`: Periodic follow-up scheduler

Run migrations inside the backend container:

```bash
docker compose exec backend alembic upgrade head
```

---

## 4. Local Development (Without Docker)

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate # macOS/Linux

pip install -r requirements.txt
copy .env.example .env

uvicorn backend.main:app --reload --port 8000
```

Without `DATABASE_URL` pointing to PostgreSQL, the backend defaults to local SQLite (`sqlite:///./leadhunter_saas.db`) and automatically initializes tables on startup.

---

## 5. Production Deployment Targets

### Backend (Render / Railway / Fly.io)
1. Connect the GitHub repository.
2. Build with `Dockerfile` (target: backend).
3. Configure environment variables (`DATABASE_URL`, `REDIS_URL`, `JWT_SECRET_KEY`, `ENCRYPTION_KEY`, `CORS_ORIGINS`, `DRY_RUN`, provider keys).
4. Set pre-deploy/start command:
   ```bash
   alembic upgrade head && uvicorn backend.main:app --host 0.0.0.0 --port $PORT
   ```
5. Health check path: `/health`

### Celery Worker & Beat
Deploy two dedicated worker services from the same Docker image:
- Worker: `celery -A backend.celery_app worker --loglevel=info --concurrency=2`
- Beat: `celery -A backend.celery_app beat --loglevel=info`

### Frontend (Vercel)
1. Import the repository into Vercel and set **Root Directory** to `frontend`.
2. Set `NEXT_PUBLIC_API_URL=https://api.yourdomain.com`.
3. Deploy. Vercel provides automatic HTTPS and custom domain management.

### Database & Redis
- Use Managed PostgreSQL (Neon, Supabase, Render Postgres, or RDS) with automated daily backups and TLS (`?sslmode=require`).
- Use Managed Redis (Upstash, Render Key Value, or Redis Cloud) with TLS (`rediss://`).

---

## 6. Post-Deployment Checklist

- [ ] `/health` returns `{"status": "ok"}`.
- [ ] HTTPS enforced on frontend and API; HSTS/CORS configured for exact origins only.
- [ ] `JWT_SECRET_KEY` and `ENCRYPTION_KEY` are unique random production secrets.
- [ ] `DRY_RUN=true` verified before enabling live outbound sending.
- [ ] WhatsApp webhook URL (`https://api.yourdomain.com/api/v1/integrations/webhooks/whatsapp`) verified with `WHATSAPP_WEBHOOK_VERIFY_TOKEN` and `WHATSAPP_APP_SECRET`.
- [ ] Database backups enabled and restore procedure tested.
- [ ] Rate limits and logging/monitoring configured (Sentry DSN optional).

---

## 7. Troubleshooting

- **Database connection refused:** Verify `DATABASE_URL` format (`postgresql://user:pass@host:5432/dbname?sslmode=require`).
- **CORS error in browser:** Add exact frontend origin (e.g., `https://app.yourdomain.com`) to `CORS_ORIGINS` comma-separated list.
- **Celery tasks stuck in pending:** Confirm `REDIS_URL` matches across backend, worker, and beat services.
- **WhatsApp webhook returns 403:** Ensure `WHATSAPP_WEBHOOK_VERIFY_TOKEN` matches Meta Developer Console exactly.
