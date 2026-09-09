# LeadHunter AI

LeadHunter AI is a Python-based lead generation and outreach pipeline for discovering local businesses, checking their websites, scoring opportunities, generating personalized messages, and sending approved outreach.

The project is designed around a human approval gate. Leads are discovered and enriched first; outreach should remain in dry-run mode until the generated messages and approval queue have been reviewed.

## Features

- Google Maps lead discovery through SerpAPI
- Lead normalization and duplicate detection
- Website classification: valid, broken, social-only, directory-only, or missing
- Quality scoring and HOT/WARM qualification
- AI-generated email and WhatsApp messages through OpenRouter
- Demo URL generation and verification
- Google Sheets synchronization
- Approval queue before outreach
- Email and WhatsApp delivery adapters with rate limits
- Follow-up processing for previously contacted leads
- SQLite persistence

## Project Structure

```text
main.py                    Pipeline entry point
config.py                  Environment-backed configuration
database.py                SQLite connection and persistence
models.py                  Lead model and status values

discovery/                 SerpAPI discovery
processing/                Normalization, deduplication, website checks, scoring
ai/                        OpenRouter personalization
approval/                  Approval queue and review workflow
outreach/                  Email, WhatsApp, and rate limiting
followup/                  Follow-up scheduling and processing
demo/                      Demo URL generation and preview server
app_logging/               Google Sheets and run logging
sukracollabs-automation/   Standalone legacy outreach examples
test_*.py                  Integration-style tests
```

## Requirements

- Python 3.10 or newer
- SerpAPI key for discovery
- OpenRouter key for AI personalization
- Google service-account credentials and Sheet ID for Sheets sync
- Gmail app password for email sending
- Meta WhatsApp Cloud credentials for WhatsApp sending

## Setup

1. Clone the repository:

   ```bash
   git clone https://github.com/MDADILIFTEKHAR/LeadHunter-AI-Autonomous-Lead-Generation-Outreach.git
   cd LeadHunter-AI-Autonomous-Lead-Generation-Outreach
   ```

2. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   .venv\\Scripts\\activate       # Windows
   source .venv/bin/activate      # macOS/Linux
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Create local configuration:

   ```bash
   copy .env.example .env       # Windows
   cp .env.example .env         # macOS/Linux
   ```

   Fill in the required values in `.env`. Put the Google service-account JSON at the configured path, or set `GOOGLE_CREDS_PATH` to its location.

## Running the Pipeline

The main command requires a city and business type:

```bash
python main.py --city "Delhi" --type "dentists" --max 10
```

To process scheduled follow-ups:

```bash
python main.py --city "Delhi" --type "dentists" --followups
```

Set `DRY_RUN=true` while configuring and testing. In dry-run mode, outreach adapters do not send real messages. The pipeline still writes local state to SQLite and may update configured Sheets depending on the workflow.

The demo preview server can be started with:

```bash
uvicorn demo.server:app --reload
```

## Tests

Run the test suite with:

```bash
python -m pytest -q
```

Tests use the local SQLite database and may make network-related checks in discovery or website verification. Keep API-backed tests configured for mocks or run them in an isolated development environment.

## Configuration and Security

Never commit `.env`, `credentials.json`, database files, logs, API keys, tokens, or Gmail app passwords. `.gitignore` excludes these files and `.env.example` documents the required variable names.

If a credential has ever been stored in this project or shared publicly, revoke it and create a replacement before using this repository. Use a dedicated Gmail app password and keep `DRY_RUN=true` until the approval workflow has been verified.

## Pipeline Flow

```text
Discovery -> Deduplication -> Website Check -> Scoring
    -> AI Personalization -> Demo URL -> Google Sheets
    -> Human Approval -> Email/WhatsApp Outreach -> Follow-ups
```

## Current Limitations

- Discovery, AI generation, Sheets sync, and delivery depend on external services.
- The application is currently a command-line pipeline with local SQLite state.
- Production deployment, queue durability, and provider-specific retry policies should be hardened before unattended operation.

## License

No license has been selected yet. Add a license before accepting external contributions or distributing the project.
