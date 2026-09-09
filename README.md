# LeadHunter AI

> Discover better prospects. Understand their digital presence. Reach out with context.

LeadHunter AI is an end-to-end Python pipeline for finding local businesses, evaluating their online presence, prioritizing opportunities, generating tailored outreach, and sending only after human approval.

The system is built for practical sales operations: every lead is stored, scored, enriched, and traceable through SQLite. The approval gate and default dry-run mode keep automation reviewable before any real email or WhatsApp message is sent.

## What It Does

| Stage | Responsibility | Result |
| --- | --- | --- |
| Discover | Search Google Maps through SerpAPI | New local business leads |
| Clean | Normalize fields and remove duplicates | Consistent lead records |
| Inspect | Check websites and classify online presence | Website opportunity signals |
| Score | Combine business and website signals | HOT, WARM, or unqualified lead |
| Personalize | Generate concise messages through OpenRouter | Email and WhatsApp drafts |
| Demonstrate | Create and verify demo URLs | A concrete preview to share |
| Approve | Present messages for human review | Approved outreach queue |
| Reach | Send through email or WhatsApp adapters | Logged outreach activity |
| Follow up | Apply timing rules to contacted leads | Controlled follow-up messages |

## Architecture

```mermaid
flowchart LR
    CLI[main.py\nCLI orchestrator] --> DISC[Discovery\nSerpAPI]
    DISC --> PROC[Processing\nnormalize, deduplicate, website check, scoring]
    PROC --> DB[(SQLite\nleadhunter.db)]
    DB --> AI[AI personalization\nOpenRouter]
    AI --> DEMO[Demo URL\ngeneration and verification]
    DEMO --> SHEETS[Google Sheets\noptional sync]
    SHEETS --> APPROVAL[Human approval\nqueue]
    APPROVAL --> OUTREACH[Outreach adapters\nEmail and WhatsApp]
    OUTREACH --> DB
    DB --> FOLLOWUP[Follow-up engine]
    FOLLOWUP --> APPROVAL
```

### Design Principles

- **Human in the loop:** AI drafts messages; a person approves them before delivery.
- **Provider boundaries:** Discovery, AI, Sheets, email, and WhatsApp integrations are isolated in focused modules.
- **Resumable state:** SQLite records lead status, errors, outreach status, and follow-up count.
- **Dry-run first:** `DRY_RUN=true` is the recommended starting configuration.
- **Operational visibility:** Logs, status fields, and a final pipeline summary make each run inspectable.

## Pipeline Flow

```mermaid
flowchart TD
    START([Start]) --> INPUT[City and business type]
    INPUT --> SEARCH[Discover leads]
    SEARCH --> DEDUPE[Normalize and deduplicate]
    DEDUPE --> CHECK{Website present?}
    CHECK -->|Yes| VERIFY[Verify and classify website]
    CHECK -->|No| SCORE[Score opportunity]
    VERIFY --> SCORE
    SCORE --> QUALIFY{HOT or WARM?}
    QUALIFY -->|No| DONE([Stored as unqualified])
    QUALIFY -->|Yes| PERSONALIZE[Generate personalized drafts]
    PERSONALIZE --> DEMO[Generate demo URL]
    DEMO --> REVIEW[Human approval queue]
    REVIEW --> DECISION{Approved?}
    DECISION -->|No| HOLD([Rejected or held])
    DECISION -->|Yes| SEND[Send in configured mode]
    SEND --> TRACK[Update status and timestamps]
    TRACK --> FOLLOW[Follow-up scheduler]
    FOLLOW --> DONE2([Run complete])
```

## Repository Map

```text
main.py                    CLI pipeline orchestrator
config.py                  Environment-backed configuration
database.py                SQLite connection and persistence
models.py                  Lead model and lifecycle statuses

discovery/                 SerpAPI lead discovery
processing/                Normalization, deduplication, website checks, scoring
ai/                        OpenRouter message generation
approval/                  Approval queue and review workflow
outreach/                  Email, WhatsApp, and rate limiting
followup/                  Follow-up scheduling and processing
demo/                      Demo URL generation and preview server
app_logging/               Google Sheets and run logging
sukracollabs-automation/   Standalone outreach examples and deployment notes
test_*.py                  Integration-style tests
```

## Requirements

- Python 3.10 or newer
- SerpAPI key for lead discovery
- OpenRouter key for AI personalization
- Google service-account credentials and Sheet ID for Sheets sync
- Gmail app password for email sending
- Meta WhatsApp Cloud credentials for WhatsApp sending

## Quick Start

```bash
git clone https://github.com/MDADILIFTEKHAR/LeadHunter-AI-Autonomous-Lead-Generation-Outreach.git
cd LeadHunter-AI-Autonomous-Lead-Generation-Outreach

python -m venv .venv
.venv\\Scripts\\activate       # Windows
# source .venv/bin/activate      # macOS/Linux

pip install -r requirements.txt
copy .env.example .env          # Windows
# cp .env.example .env           # macOS/Linux
```

Fill in `.env` with your own credentials. Keep the Google service-account JSON at the configured `GOOGLE_CREDS_PATH` location. Never commit either `.env` or the credentials JSON file.

## Run It

Start with dry-run mode and a small batch:

```bash
python main.py --city "Delhi" --type "dentists" --max 10
```

Process scheduled follow-ups:

```bash
python main.py --city "Delhi" --type "dentists" --followups
```

Start the demo preview server:

```bash
uvicorn demo.server:app --reload
```

This also opens the LeadHunter workspace at `http://127.0.0.1:8000/`. Enter any address or area and a business niche to discover leads, inspect their details, and open the selected business in Google Maps. The dashboard uses the same SQLite database and discovery service as the command-line pipeline.

The command-line help is always available with `python main.py --help`.

## Configuration

All runtime settings are read from environment variables. See [.env.example](.env.example) for the complete list.

Important settings include:

- `DRY_RUN=true`: prevent real outreach while testing
- `SERPAPI_KEY`: discovery provider credential
- `OPENROUTER_API_KEY`: AI personalization credential
- `GOOGLE_CREDS_PATH` and `GOOGLE_SHEET_ID`: optional Sheets integration
- `SENDER_EMAIL` and `GMAIL_APP_PASSWORD`: email adapter credentials
- `WHATSAPP_TOKEN` and `WHATSAPP_PHONE_ID`: WhatsApp Cloud credentials
- `MAX_EMAILS_PER_HOUR` and `MAX_WHATSAPP_PER_HOUR`: delivery limits

## Tests and Validation

```bash
python -m pytest -q
python -m compileall -q ai approval app_logging demo discovery followup outreach processing utils main.py config.py database.py models.py
```

Tests use local SQLite state. External-service tests should use mocks or a dedicated development environment. The current personalizer test still targets an older Anthropic mock and should be updated to mock the OpenRouter call directly.

## Security and Responsible Outreach

Never commit `.env`, `credentials.json`, database files, logs, API keys, tokens, or Gmail app passwords. The repository `.gitignore` excludes these files, and `.env.example` contains placeholders only.

Use a dedicated sending account, respect provider policies and applicable anti-spam laws, keep outreach rate-limited, and verify every generated message before enabling live delivery. If a credential has ever been exposed, revoke it and issue a replacement.

## Current Limitations

- Discovery, AI generation, Sheets sync, and delivery depend on external providers.
- The application currently uses a local SQLite database and command-line orchestration.
- Production deployment needs durable queues, secret management, monitoring, and provider-specific retry policies.

## License

This project is available under the [MIT License](LICENSE). You may use, modify, and distribute it under the terms of that license.
