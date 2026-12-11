
from getpass import getpass

from contextlib import closing

from werkzeug.security import generate_password_hash

from database import get_db_connection

import sqlite3


# ==========================================
# CREATE ADMINISTRATOR ACCOUNT
# ==========================================

def create_admin():

    print("=" * 45)

    print("FARM MANAGEMENT SYSTEM")

    print("CREATE ADMINISTRATOR ACCOUNT")

    print("=" * 45)


    # Collect administrator information

    full_name = input(
        "Enter full name: "
    ).strip()

    username = input(
        "Enter username: "
    ).strip()

    password = getpass(
        "Enter password (minimum 6 characters): "
    )

    confirm_password = getpass(
        "Confirm password: "
    )


    # Validate full name and username

    if not full_name or not username:

        print(
            "Full name and username are required."
        )

        return


    # Validate password length

    if len(password) < 6:

        print(
            "Password must have at least 6 characters."
        )

        return


    # Confirm password

    if password != confirm_password:

        print("Passwords do not match.")

        return


    # Generate secure password hash

    password_hash = generate_password_hash(
        password
    )


    # Save administrator to database

    try:

        with closing(
            get_db_connection()
        ) as conn:

            with conn:

                conn.execute("""

                    INSERT INTO users
                    (
                        full_name,
                        username,
                        password_hash,
                        role,
                        is_active
                    )

                    VALUES (?, ?, ?, 'admin', 1)

                """, (
                    full_name,
                    username,
                    password_hash
                ))


        print("\n" + "=" * 45)

        print("ADMINISTRATOR CREATED SUCCESSFULLY")

        print("=" * 45)

        print(f"Full Name: {full_name}")

        print(f"Username: {username}")

        print("Role: Administrator")

        print("Status: Active")

        print("\nYou can now log in to the system.")


    except sqlite3.IntegrityError:

        print(
            "Username already exists. "
            "Please choose another username."
        )


    except sqlite3.Error as error:

        print(f"Database error: {error}")


# ==========================================
# RUN ADMINISTRATOR CREATION
# ==========================================

if __name__ == "__main__":

    create_admin()
