"""Regression tests using isolated temporary SQLite databases."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from werkzeug.security import generate_password_hash
from app import app
import database
from finance import current_balances


class FinanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        original = database.DATABASE
        self.addCleanup(setattr, database, "DATABASE", original)
        database.DATABASE = Path(self.tmp.name) / "test.db"
        self.today = date.today().isoformat()
        self.yesterday = (date.today() - timedelta(days=1)).isoformat()
        # Seed the old schema before the app migrates it.
        with closing(sqlite3.connect(database.DATABASE)) as c, c:
            c.executescript((database.BASE_DIR / "schema.sql").read_text())
            c.executemany("INSERT INTO users(full_name,username,password_hash,role) VALUES(?,?,?,?)", [
                ("Boss", "boss", generate_password_hash("boss123"), "admin"),
                ("Worker", "worker", generate_password_hash("worker123"), "attendant"),
                ("Unused", "unused", generate_password_hash("unused123"), "attendant"),
            ])
            c.execute("INSERT INTO milk_prices(price_per_cup,effective_from,set_by) VALUES(500,?,1)", (self.yesterday,))
            c.execute("INSERT INTO milk_sales(sale_date,price_id,cups_sold,unit_price,recorded_by) VALUES(?,1,100,500,1)", (self.today,))
            c.execute("INSERT INTO expenses(expense_date,category_id,description,amount,recorded_by) VALUES(?,1,'Feed',10000,1)", (self.today,))
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.login("boss", "boss123")

    def login(self, username, password):
        self.client.get("/login")
        self.post("/login", username=username, password=password)
        self.assertEqual(self.client.get("/").status_code, 200)

    def post(self, path, status=302, **data):
        with self.client.session_transaction() as session:
            data["csrf_token"] = session["csrf_token"]
        response = self.client.post(path, data=data)
        self.assertEqual(response.status_code, status, path)
        return response

    def balance(self):
        with closing(database.get_db_connection()) as c:
            return current_balances(c)

    def scalar(self, sql):
        with closing(database.get_db_connection()) as c:
            return c.execute(sql).fetchone()[0]

    def withdraw(self, mode="partial", amount="10000", password="boss123", **extra):
        b = self.balance()
        fields = dict(mode=mode, amount=amount, password=password,
                      cycle=b["reset"]["reset_id"] if b["reset"] else 0,
                      expected_balance=b["net_income"], note="Received")
        fields.update(extra)
        self.post("/withdrawals", **fields)

    def reset(self, **extra):
        b = self.balance()
        fields = dict(password="boss123", confirm="RESET", note="New shift",
                      cycle=b["reset"]["reset_id"] if b["reset"] else 0)
        fields.update({"expected_"+k: b[k] for k in ("income","expenses","cups","withdrawals","net_income")})
        fields.update(extra)
        self.post("/accounting-reset", **fields)

    def test_migration_withdrawals_and_reset(self):
        self.assertEqual(self.scalar("PRAGMA user_version"), 1)
        self.assertEqual(self.balance()["net_income"], 40000)
        self.assertEqual(self.client.get("/cash-management").status_code, 200)
        self.withdraw(amount="40001")
        self.withdraw(amount="-1")
        self.withdraw(password="bad")
        self.withdraw(expected_balance="123")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM boss_withdrawals"), 0)
        self.withdraw()
        self.assertEqual(self.balance()["net_income"], 30000)
        self.assertEqual(self.scalar("SELECT amount FROM boss_withdrawals"), 10000)
        self.assertEqual(self.scalar("SELECT signer_name FROM boss_withdrawals"), "Boss")
        self.assertIn(b"30,000", self.client.get("/").data)
        self.withdraw(mode="full", amount="")
        self.assertEqual(self.balance()["net_income"], 0)
        self.assertEqual(self.balance()["withdrawals"], 40000)
        self.withdraw(mode="full")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM boss_withdrawals"), 2)
        self.reset(confirm="wrong")
        self.assertEqual(self.balance()["cups"], 100)
        self.reset(expected_cups=101)
        self.assertEqual(self.balance()["cups"], 100)
        self.reset()
        self.assertEqual([self.balance()[k] for k in ("income","expenses","withdrawals","cups","net_income")], [0]*5)
        self.assertEqual(self.scalar("SELECT closing_cups FROM accounting_resets"), 100)
        self.assertEqual(self.scalar("SELECT total_income FROM v_financial_report"), 50000)
        self.assertEqual(self.scalar("SELECT total_expenses FROM v_financial_report"), 10000)
        self.assertEqual(self.scalar("SELECT total_withdrawals FROM v_financial_report"), 40000)
        self.assertEqual(self.scalar("SELECT operating_profit FROM v_financial_report"), 40000)
        # Backdated new records count toward the new cycle; deleting earlier
        # entries does not change the new cycle or frozen reset snapshot.
        self.post("/milk-sales", sale_date=self.yesterday, cups_sold=20)
        self.assertEqual(self.balance()["net_income"], 10000)
        self.post("/entries/sale/1/delete")
        self.assertEqual(self.balance()["net_income"], 10000)
        self.assertEqual(self.scalar("SELECT closing_cups FROM accounting_resets"), 100)
        report = self.client.get("/reports?period=yearly")
        self.assertEqual(report.status_code, 200)
        self.assertIn(b"Boss withdrawal", report.data)
        self.assertIn(b"Accounting reset", report.data)
        self.assertIn(b"Entry deleted", report.data)
        for section in ("daily", "activity"):
            for fmt in ("csv", "pdf"):
                self.assertEqual(self.client.get(f"/reports?section={section}&format={fmt}").status_code, 200)
        self.reset()
        self.assertEqual(self.balance()["net_income"], 0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM accounting_resets"), 2)

    def test_delete_entries_and_permissions(self):
        self.post("/cows", tag_number="C1", cow_name="Daisy")
        self.post("/treatments", expense_date=self.today, cow_id=1,
                  diagnosis="Test", treatment_given="Care", amount=5000)
        for page in ("/cows", "/treatments", "/expenses", "/milk-sales", "/milk-prices", "/users"):
            response = self.client.get(page)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Delete", response.data)
        # Referenced cow/price and logged-in user cannot be deleted.
        self.post("/entries/cow/1/delete")
        self.post("/entries/price/1/delete")
        self.post("/entries/user/1/delete")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM cows"), 1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM milk_prices"), 1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM users"), 3)
        self.post("/entries/treatment/1/delete")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM cow_treatments"), 0)
        self.assertEqual(self.balance()["expenses"], 10000)
        # Also test deleting through the paired expense.
        self.post("/treatments", expense_date=self.today, cow_id=1,
                  diagnosis="Test again", treatment_given="Care", amount=3000)
        self.post("/entries/expense/3/delete")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM cow_treatments"), 0)
        self.post("/entries/cow/1/delete")
        self.post("/entries/user/3/delete")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM cows"), 0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM users"), 2)
        self.withdraw()
        self.post("/entries/withdrawal/1/delete")
        self.assertEqual(self.balance()["net_income"], 40000)
        self.assertEqual(self.scalar("SELECT original_amount FROM entry_deletions WHERE entry_type='withdrawal'"),10000)
        self.post("/logout")
        self.login("worker","worker123")
        self.assertEqual(self.client.get("/cash-management").status_code,403)
        self.post("/withdrawals", status=403)
        self.post("/accounting-reset", status=403)
        self.post("/entries/sale/1/delete",status=403)
        self.post("/entries/expense/1/delete",status=403)
        self.post("/entries/price/1/delete",status=403)
        self.post("/milk-sales", sale_date=self.today,cups_sold=2)
        self.post("/entries/sale/2/delete")
        self.assertEqual(self.balance()["cups"],100)
        self.assertEqual(self.client.post("/entries/sale/1/delete").status_code,400)
        self.post("/logout")
        self.login("boss","boss123")
        self.post("/entries/sale/1/delete")
        self.post("/entries/price/1/delete")
        self.post("/entries/expense/1/delete")
        self.assertEqual(self.balance()["net_income"],0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM milk_prices"),0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM expenses"),0)

class AdministratorSetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        original = database.DATABASE
        self.addCleanup(setattr, database, "DATABASE", original)
        database.DATABASE = Path(tmp.name) / "test.db"
        with closing(sqlite3.connect(database.DATABASE)) as c, c:
            c.executescript((database.BASE_DIR / "schema.sql").read_text())
            c.execute("INSERT INTO users(full_name,username,password_hash,role) VALUES(?,?,?,?)",
                      ("Existing Worker", "worker", generate_password_hash("worker123"), "attendant"))
        app.config["TESTING"] = True
        self.client = app.test_client()

    def register(self, username, role, **request_options):
        with self.client.session_transaction() as s:
            token = s["csrf_token"]
        return self.client.post("/register", data={
            "csrf_token": token, "full_name": username, "username": username,
            "password": "test123", "confirm_password": "test123", "role": role,
        }, **request_options)

    def count_admins(self):
        with closing(database.get_db_connection()) as conn:
            return conn.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]

    def test_first_administrator_and_existing_attendant(self):
        page = self.client.get("/register")
        self.assertIn(b'<option value="admin">Administrator (Boss)</option>', page.data)
        # The original attendant remains; creating the first admin is separate.
        self.assertEqual(self.register("boss", "admin").status_code, 302)
        self.assertEqual(self.count_admins(), 1)
        page = self.client.get("/register")
        self.assertIn(b'<option value="admin" disabled>Administrator (Boss)</option>', page.data)
        self.assertIn(b"An administrator account already exists", page.data)
        # A crafted role submission after setup must not create another admin.
        self.assertEqual(self.register("intruder", "admin").status_code, 302)
        self.assertEqual(self.count_admins(), 1)
        with closing(database.get_db_connection()) as conn:
            self.assertEqual(conn.execute("SELECT role FROM users WHERE username='worker'").fetchone()[0], "attendant")
            self.assertIsNone(conn.execute("SELECT role FROM users WHERE username='intruder'").fetchone())
        self.assertEqual(self.register("newworker", "attendant").status_code, 302)
        self.client.get("/login")
        with self.client.session_transaction() as s:
            token = s["csrf_token"]
        self.client.post("/login", data={"csrf_token": token, "username": "boss", "password": "test123"})
        self.assertEqual(self.client.get("/cash-management").status_code, 200)
        self.assertIn(b"Cash Management", self.client.get("/").data)

    def test_remote_client_cannot_bootstrap_administrator(self):
        remote = {"environ_overrides": {"REMOTE_ADDR": "192.168.1.12"}}
        page = self.client.get("/register", **remote)
        self.assertIn(b'<option value="admin" disabled>Administrator (Boss)</option>', page.data)
        self.assertIn(b"only available on the server computer", page.data)
        self.assertEqual(self.register("remoteadmin", "admin", **remote).status_code, 302)
        self.assertEqual(self.count_admins(), 0)
        self.assertEqual(self.register("forwarded", "admin", headers={"X-Forwarded-For": "192.168.1.12"}).status_code, 302)
        self.assertEqual(self.count_admins(), 0)
        self.assertEqual(self.register("remoteworker", "attendant", **remote).status_code, 302)
        self.assertEqual(self.count_admins(), 0)


if __name__ == "__main__":
    unittest.main()
