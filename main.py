import argparse
import os
import sqlite3
import sys
if sys.version_info >= (3, 7):
    sys.stdout.reconfigure(encoding='utf-8')

from datetime import datetime
from config import config
from database import init_db, get_connection
from discovery.serpapi_search import discover_leads
from processing.deduplicate import deduplicate_leads
from processing.website_checker import process_website_verification
from processing.lead_scorer import score_and_qualify_leads
from ai.personalizer import personalize_qualified_leads
from demo.url_generator import generate_demo_urls
from app_logging.sheets_logger import sync_lead_to_sheets, setup_sheets, log_run_summary
from approval.approval_queue import init_approval_table, move_to_approval_queue
from approval.approval_viewer import show_pending_approvals
from outreach.email_sender import send_emails
from outreach.whatsapp_sender import send_whatsapp
from followup.followup_engine import process_followups
from utils.logger import logger
from models import LeadStatus, Lead

def print_header(text):
    print(f"\n{'='*60}\n{text:^60}\n{'='*60}")

def get_pipeline_stats():
    """
    Queries the database to generate a final summary.
    """
    with get_connection() as conn:
        cursor = conn.cursor()

        total_discovered = cursor.execute("SELECT count(*) FROM leads").fetchone()[0]
        valid_sites = cursor.execute("SELECT count(*) FROM leads WHERE website_status = 'VALID_WEBSITE'").fetchone()[0]
        invalid_sites = cursor.execute("SELECT count(*) FROM leads WHERE website_status IN ('NO_WEBSITE', 'BROKEN_WEBSITE', 'SOCIAL_ONLY', 'DIRECTORY_ONLY', 'DOMAIN_ONLY')").fetchone()[0]

        hot_leads = cursor.execute("SELECT count(*) FROM leads WHERE lead_tier = 'HOT'").fetchone()[0]
        warm_leads = cursor.execute("SELECT count(*) FROM leads WHERE lead_tier = 'WARM'").fetchone()[0]

        demo_ready = cursor.execute("SELECT count(*) FROM leads WHERE demo_status = 'READY'").fetchone()[0]
        pending_approval = cursor.execute("SELECT count(*) FROM approvals WHERE approval_status = 'PENDING_APPROVAL'").fetchone()[0]

        sent_email = cursor.execute("SELECT count(*) FROM leads WHERE email_status IN ('SENT', 'DRY_RUN_SENT')").fetchone()[0]
        sent_wa = cursor.execute("SELECT count(*) FROM leads WHERE whatsapp_status IN ('SENT', 'DRY_RUN_SENT')").fetchone()[0]

        failures = cursor.execute("SELECT count(*) FROM leads WHERE error_log IS NOT NULL AND error_log != ''").fetchone()[0]

        return {
            "discovered": total_discovered,
            "valid_sites": valid_sites,
            "invalid_sites": invalid_sites,
            "hot": hot_leads,
            "warm": warm_leads,
            "demo_ready": demo_ready,
            "awaiting_approval": pending_approval,
            "sent": max(sent_email, sent_wa),
            "failures": failures
        }

def main():
    parser = argparse.ArgumentParser(description="LeadHunter AI Master Orchestrator")
    parser.add_argument("--city", required=True, help="City to search in")
    parser.add_argument("--type", required=True, help="Business type (e.g. restaurants)")
    parser.add_argument("--max", type=int, default=10, help="Max leads to discover")
    parser.add_argument("--followups", action="store_true", help="Process pending follow-ups")
    args = parser.parse_args()

    # 1. Validate Input
    if not args.city or not args.type:
        print("Error: --city and --type are required.")
        sys.exit(1)

    print_header("🚀 STARTING LEADHUNTER AI PIPELINE")
    print(f"Target: {args.type} in {args.city} (Max: {args.max})")
    print(f"Mode: {'DRY RUN (No actual sends)' if config.DRY_RUN else 'LIVE MODE'}")

    # Setup
    init_db()
    init_approval_table()
    setup_sheets()

    if args.followups:
        print_header("🔄 PROCESSING FOLLOW-UPS")
        process_followups()

        # After generating follow-ups, show approval and send
        print_header("Step 8: Human Approval Gate")
        show_pending_approvals()

        print_header("Step 9: Outreach Execution")
        email_sent = send_emails()
        wa_sent = send_whatsapp()
        print(f"Emails processed: {email_sent} | WhatsApp processed: {wa_sent}")

        print("\nFollow-up cycle complete.")
        return

    # 2. Discover
    print_header("Step 1: Discovery")
    discovery_limit = min(args.max, config.MAX_LEADS)
    new_leads = discover_leads(args.city, args.type, discovery_limit)
    print(f"Discovered {len(new_leads)} new businesses.")

    # 3. Normalize and Deduplicate
    print_header("Step 2: Normalization & Deduplication")
    if new_leads:
        deduped_leads = deduplicate_leads(new_leads)
        dupes_removed = len(new_leads) - len(deduped_leads)
        print(f"Removed {dupes_removed} duplicates.")
    else:
        deduped_leads = []

    # 4. Website Verification
    print_header("Step 3: Website Verification")
    verified_count = process_website_verification(batch_size=5)
    print(f"Verified {verified_count} websites.")

    # 5. Score and Qualify
    print_header("Step 4: Scoring & Qualification")
    qualified_count = score_and_qualify_leads()
    print(f"Qualified {qualified_count} leads.")

    # 6. AI Personalization
    print_header("Step 5: AI Personalization")
    personalized_count = personalize_qualified_leads()
    print(f"Personalized messages for {personalized_count} leads.")

    # 7. Demo URLs
    print_header("Step 6: Demo URL Generation")
    demo_count = generate_demo_urls()
    print(f"Generated and verified {demo_count} demo URLs.")

    # 8. Sync to Google Sheets
    print_header("Step 7: Syncing to Google Sheets")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads")
        all_leads_rows = cursor.fetchall()

    for row in all_leads_rows:
        lead = Lead(
            lead_id=row[0], business_name=row[1], category=row[2], city=row[3], phone=row[4],
            address=row[5], website_url=row[6], website_status=row[7], email=row[8],
            instagram=row[9], facebook=row[10], lead_score=row[11], lead_tier=row[12],
            qualification_reason=row[13], demo_url=row[14], demo_status=row[15],
            email_message=row[16], whatsapp_message=row[17], approval_status=row[18],
            email_status=row[19], whatsapp_status=row[20], source_url=row[21],
            raw_data=row[22], status=LeadStatus(row[23]), created_at=row[24],
            updated_at=row[25], error_log=row[26], quality_score=row[27]
        )
        sync_lead_to_sheets(lead)
    print("All leads synced to Google Sheets.")

    # 9. Approval Queue
    print_header("Step 8: Human Approval Gate")
    move_to_approval_queue()
    show_pending_approvals()

    # 10. Outreach
    print_header("Step 9: Outreach Execution")
    email_sent = send_emails()
    wa_sent = send_whatsapp()
    print(f"Emails processed: {email_sent} | WhatsApp processed: {wa_sent}")

    # 11. Log Final Run Summary
    print_header("Step 10: Finalizing Run")
    stats = get_pipeline_stats()
    # For the summary, if this run discovered new leads, we use those
    # otherwise we use the DB totals.
    log_run_summary(args.city, args.type, stats)

    # Final Summary Report
    print("\n" + "="*60)
    print(f"{'FINAL RUN SUMMARY':^60}")
    print("="*60)
    print(f"Discovered:          {stats['discovered']}")
    print(f"Valid Websites:      {stats['valid_sites']}")
    print(f"No/Broken Websites:  {stats['invalid_sites']}")
    print(f"HOT Leads:           {stats['hot']}")
    print(f"WARM Leads:          {stats['warm']}")
    print(f"Demo URLs Ready:    {stats['demo_ready']}")
    print(f"Awaiting Approval:    {stats['awaiting_approval']}")
    print(f"Sent (or DRY RUN):   {stats['sent']}")
    print(f"Failures:            {stats['failures']}")
    print("="*60)

if __name__ == "__main__":
    main()
