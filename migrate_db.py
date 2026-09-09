import sqlite3
from database import get_connection

def migrate_db():
    with get_connection() as conn:
        cursor = conn.cursor()

        # Add followup_count
        try:
            cursor.execute("ALTER TABLE leads ADD COLUMN followup_count INTEGER DEFAULT 0")
            print("Added followup_count column.")
        except sqlite3.OperationalError:
            print("followup_count column already exists.")

        # Add last_contacted_at
        try:
            cursor.execute("ALTER TABLE leads ADD COLUMN last_contacted_at TEXT")
            print("Added last_contacted_at column.")
        except sqlite3.OperationalError:
            print("last_contacted_at column already exists.")

        conn.commit()

if __name__ == "__main__":
    migrate_db()
