
import tempfile
import unittest
import sqlite3
from contextlib import closing

from pathlib import Path
from datetime import date, timedelta
from werkzeug.security import generate_password_hash

import database
from app import app


class Smoke(unittest.TestCase):

    def test_workflow(self):

        # Create a temporary database for testing

        with tempfile.TemporaryDirectory() as tmp:

            original = database.DATABASE

            database.DATABASE = Path(tmp) / "test.db"

            try:

                # =====================================
                # 1. INITIALIZE TEST DATABASE
                # =====================================

                with closing(sqlite3.connect(database.DATABASE)) as c, c:

                    c.executescript(
                        (database.BASE_DIR / "schema.sql").read_text()
                    )

                    c.execute(
                        """
                        INSERT INTO users
                        (
                            full_name,
                            username,
                            password_hash,
                            role
                        )
                        VALUES ('Admin', 'admin', ?, 'admin')
                        """,
                        (generate_password_hash("secret123"),)
                    )

                app.config["TESTING"] = True

                client = app.test_client()

                today = date.today().isoformat()


                # =====================================
                # 2. POST REQUEST HELPER
                # =====================================

                def post(path, **data):

                    with client.session_transaction() as s:

                        data["csrf_token"] = s["csrf_token"]

                    response = client.post(
                        path,
                        data=data
                    )

                    self.assertIn(
                        response.status_code,
                        [200, 302]
                    )

                    return response


                # =====================================
                # 3. TEST ACCOUNT REGISTRATION
                # =====================================

                client.get("/register")

                post(
                    "/register",
                    full_name="Worker",
                    username="worker",
                    password="123456",
                    confirm_password="123456"
                )


                # =====================================
                # 4. TEST ADMINISTRATOR LOGIN
                # =====================================

                client.get("/login")

                post(
                    "/login",
                    username="admin",
                    password="secret123"
                )


                # =====================================
                # 5. TEST ALL MAIN APPLICATION PAGES
                # =====================================

                pages = [
                    "/",
                    "/milk-prices",
                    "/milk-sales",
                    "/users",
                    "/cows",
                    "/expenses",
                    "/treatments",
                    "/reports",
                    "/backup"
                ]

                for page in pages:

                    self.assertEqual(
                        client.get(page).status_code,
                        200,
                        page
                    )


                # =====================================
                # 6. TEST MILK PRICE MANAGEMENT
                # =====================================

                post(
                    "/milk-prices",
                    price_per_cup="500",
                    effective_from=today
                )


                # =====================================
                # 7. TEST MILK SALES
                # =====================================

                post(
                    "/milk-sales",
                    cups_sold="100",
                    sale_date=today
                )


                # =====================================
                # 8. TEST COW REGISTRATION
                # =====================================

                post(
                    "/cows",
                    tag_number="C01",
                    cow_name="Daisy"
                )


                # =====================================
                # 9. TEST FARM EXPENSES
                # =====================================

                post(
                    "/expenses",
                    expense_date=today,
                    category_id="1",
                    cow_id="1",
                    description="Feed",
                    amount="10000"
                )


                # =====================================
                # 10. TEST COW TREATMENTS
                # =====================================

                post(
                    "/treatments",
                    expense_date=today,
                    cow_id="1",
                    diagnosis="Test",
                    treatment_given="Care",
                    amount="5000"
                )


                # =====================================
                # 11. VERIFY FINANCIAL CALCULATIONS
                # =====================================

                with closing(sqlite3.connect(database.DATABASE)) as c, c:

                    financial_results = c.execute(
                        """
                        SELECT
                            total_income,
                            total_expenses,
                            net_income
                        FROM v_daily_finances
                        """
                    ).fetchone()

                    self.assertEqual(
                        financial_results,
                        (50000, 15000, 35000)
                    )

                    treatment_count = c.execute(
                        """
                        SELECT COUNT(*)
                        FROM cow_treatments
                        """
                    ).fetchone()[0]

                    self.assertEqual(
                        treatment_count,
                        1
                    )


                # =====================================
                # 12. TEST REPORTS AND DOWNLOADS
                # =====================================

                report_pages = [

                    "/",

                    "/cows/1",

                    "/reports",

                    "/reports?period=weekly",

                    "/reports?period=yearly",

                    "/reports?period=daily",

                    "/reports?format=csv",

                    "/reports?format=pdf",

                    "/cows/1?format=pdf",

                    "/cows/1?format=csv"

                ]

                for page in report_pages:

                    self.assertEqual(
                        client.get(page).status_code,
                        200,
                        page
                    )


                # =====================================
                # 13. TEST DATABASE BACKUP
                # =====================================

                backup_response = post("/backup")

                self.assertTrue(
                    backup_response.data.startswith(
                        b"SQLite format 3"
                    )
                )


                # =====================================
                # 14. TEST ADMINISTRATOR LOGOUT
                # =====================================

                post("/logout")


                # =====================================
                # 15. TEST ATTENDANT LOGIN
                # =====================================

                client.get("/login")

                post(
                    "/login",
                    username="worker",
                    password="123456"
                )


                # =====================================
                # 16. TEST ATTENDANT PERMISSIONS
                # =====================================

                # Attendant can access milk prices

                self.assertEqual(
                    client.get("/milk-prices").status_code,
                    200
                )

                # Attendant can access milk sales

                self.assertEqual(
                    client.get("/milk-sales").status_code,
                    200
                )

                # Attendant cannot access database backup

                self.assertEqual(
                    client.get("/backup").status_code,
                    403
                )

                # Attendant cannot manage users

                self.assertEqual(
                    client.get("/users").status_code,
                    403
                )


                # =====================================
                # 17. TEST ATTENDANT NAVIGATION MENU
                # =====================================

                dashboard_response = client.get("/")

                self.assertIn(
                    b"/milk-prices",
                    dashboard_response.data
                )


                # =====================================
                # 18. TEST ATTENDANT SETTING MILK PRICE
                # =====================================

                tomorrow = (
                    date.today() + timedelta(days=1)
                ).isoformat()

                post(
                    "/milk-prices",
                    price_per_cup="600",
                    effective_from=tomorrow
                )


                # =====================================
                # 19. VERIFY ATTENDANT PRICE IN DATABASE
                # =====================================

                with closing(sqlite3.connect(database.DATABASE)) as c, c:

                    new_price = c.execute(
                        """
                        SELECT
                            p.price_per_cup,
                            u.username

                        FROM milk_prices p

                        JOIN users u
                            ON p.set_by = u.user_id

                        WHERE p.effective_from = ?
                        """,
                        (tomorrow,)
                    ).fetchone()

                    self.assertEqual(
                        new_price,
                        (600, "worker")
                    )


            finally:

                # Restore the original database connection

                database.DATABASE = original


if __name__ == "__main__":

    unittest.main()
