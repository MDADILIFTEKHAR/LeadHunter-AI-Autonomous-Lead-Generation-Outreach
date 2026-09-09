import sqlite3
from datetime import datetime
from database import get_connection
from models import LeadStatus
from app_logging.sheets_logger import sync_lead_to_sheets
from utils.logger import logger

def show_pending_approvals():
    """
    Fetches and displays all PENDING_APPROVAL leads.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT approval_id, lead_id, business_name, lead_score, lead_tier,
                   email_message, whatsapp_message, demo_url, website_status
            FROM approvals
            WHERE approval_status = 'PENDING_APPROVAL'
        ''')
        rows = cursor.fetchall()

    if not rows:
        print("\nNo leads currently pending approval. ✅")
        return []

    print("\n" + "="*80)
    print(f"{'LEAD APPROVAL QUEUE':^80}")
    print("="*80)

    for row in rows:
        app_id, lead_id, name, score, tier, email, wa, demo, ws = row

        # Email preview (first 3 lines)
        email_preview = "\n".join(email.splitlines()[:3]) if email else "No email generated"
        wa_preview = wa[:80] + "..." if wa else "No WhatsApp generated"

        print(f"\nID: {app_id} | Lead ID: {lead_id}")
        print(f"Business: {name} | Tier: {tier} | Score: {score} | Website: {ws}")
        print(f"Demo URL: {demo}")
        print("-" * 20)
        print(f"Email Preview:\n{email_preview}")
        print(f"WhatsApp Preview: {wa_preview}")
        print("-" * 80)

    return rows

def process_approval(approval_id: int, action: str, notes: str = ""):
    """
    Updates the approval status and the corresponding lead record.
    """
    with get_connection() as conn:
        cursor = conn.cursor()

        if action == 'A': # Approve
            status = 'APPROVED'
            lead_status = 'APPROVED' # We can add a specific status or keep as is
        elif action == 'R': # Reject
            status = 'REJECTED'
            lead_status = 'REJECTED'
        else: # Skip
            return False

        # Update Approval Table
        cursor.execute('''
            UPDATE approvals
            SET approval_status = ?, reviewed_at = ?, notes = ?
            WHERE approval_id = ?
        ''', (status, datetime.now().isoformat(), notes, approval_id))

        # Update Leads Table
        cursor.execute('''
            UPDATE leads SET status = ? WHERE lead_id = (
                SELECT lead_id FROM approvals WHERE approval_id = ?
            )
        ''', (lead_status, approval_id))

        conn.commit()

    # Also sync to Google Sheets
    # We need to fetch the lead object to sync it
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM leads WHERE lead_id = (SELECT lead_id FROM approvals WHERE approval_id = ?)", (approval_id,))
        row = cursor.fetchone()
        if row:
            # Construct Lead object (simplified for sync)
            from models import Lead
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

    logger.info(f"Lead {approval_id} marked as {status}.")
    return True

def run_approval_session():
    """
    Interactive terminal session for approving leads.
    """
    while True:
        pending = show_pending_approvals()
        if not pending:
            break

        try:
            choice = input("\nAction: [A]pprove / [R]eject / [S]kip / [Q]uit: ").upper()
            if choice == 'Q':
                break
            if choice == 'S':
                continue
            if choice not in ('A', 'R'):
                print("Invalid choice.")
                continue

            app_id_str = input("Enter Approval ID to process: ")
            app_id = int(app_id_str)

            # Check if ID is valid
            if not any(row[0] == app_id for row in pending):
                print("ID not found in pending list.")
                continue

            notes = input("Optional notes: ")
            process_approval(app_id, choice, notes)
            print(f"Lead {app_id} processed successfully.")

        except ValueError:
            print("Invalid ID format.")
        except Exception as e:
            print(f"An error occurred: {e}")
