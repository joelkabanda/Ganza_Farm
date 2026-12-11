
import sqlite3

from pathlib import Path

from contextlib import closing


# ==========================================
# DATABASE LOCATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

DATABASE = BASE_DIR / "Ganza_db.db"


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db_connection():

    if not DATABASE.is_file():

        raise FileNotFoundError(
            f"Database not found: {DATABASE}"
        )

    conn = sqlite3.connect(
        DATABASE.as_uri() + "?mode=rw",
        uri=True,
        timeout=30
    )

    conn.row_factory = sqlite3.Row

    # Enable foreign key relationships

    conn.execute("PRAGMA foreign_keys = ON")

    # Wait up to 30 seconds for temporary locks

    conn.execute("PRAGMA busy_timeout = 30000")

    return conn


# ==========================================
# TEST DATABASE CONNECTION
# ==========================================

if __name__ == "__main__":

    try:

        with closing(get_db_connection()) as conn:

            print("=" * 45)

            print("DATABASE CONNECTED SUCCESSFULLY")

            print("=" * 45)

            print(f"Database: {DATABASE}")

            tables = conn.execute("""

                SELECT name

                FROM sqlite_master

                WHERE type = 'table'

                AND name NOT LIKE 'sqlite_%'

                ORDER BY name

            """).fetchall()

            print("\nAvailable tables:\n")

            for table in tables:

                print(table["name"])

    except (sqlite3.Error, FileNotFoundError) as error:

        print(f"Database error: {error}")
