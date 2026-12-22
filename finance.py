"""Accounting-cycle balances, authenticated owner withdrawals and entry deletion."""
from contextlib import closing
import sqlite3

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash

from auth import admin_required, login_required
from database import get_db_connection

bp = Blueprint("finance", __name__)


def current_balances(conn):
    """IDs (not calendar dates) separate cycles, including backdated new entries."""
    reset = conn.execute(
        "SELECT * FROM accounting_resets ORDER BY reset_id DESC LIMIT 1"
    ).fetchone()
    cutoffs = tuple(reset[k] for k in
                    ("sale_cutoff", "expense_cutoff", "withdrawal_cutoff")) if reset else (0, 0, 0)
    income, cups = conn.execute(
        "SELECT COALESCE(SUM(total_amount),0), COALESCE(SUM(cups_sold),0) "
        "FROM milk_sales WHERE sale_id > ?", (cutoffs[0],)
    ).fetchone()
    expenses = conn.execute(
        "SELECT COALESCE(SUM(amount),0) FROM expenses WHERE expense_id > ?", (cutoffs[1],)
    ).fetchone()[0]
    withdrawals = conn.execute(
        "SELECT COALESCE(SUM(amount),0) FROM boss_withdrawals WHERE withdrawal_id > ?", (cutoffs[2],)
    ).fetchone()[0]
    return dict(income=income, cups=cups, expenses=expenses, withdrawals=withdrawals,
                net_income=income-expenses-withdrawals, reset=reset)


def signed_admin(conn):
    """Re-entering the authenticated admin's password is the electronic sign-off."""
    user = conn.execute("SELECT * FROM users WHERE user_id=? AND is_active=1 AND role='admin'",
                        (g.user["user_id"],)).fetchone()
    if user is None or not check_password_hash(user["password_hash"], request.form.get("password", "")):
        raise ValueError("Incorrect administrator password. No change was made.")
    return user


@bp.get("/cash-management")
@admin_required
def cash_management():
    with closing(get_db_connection()) as conn:
        conn.execute("BEGIN")
        balances = current_balances(conn)
        withdrawals = conn.execute("SELECT * FROM boss_withdrawals ORDER BY withdrawal_id DESC").fetchall()
        resets = conn.execute("SELECT * FROM accounting_resets ORDER BY reset_id DESC").fetchall()
    return render_template("cash_management.html", withdrawals_history=withdrawals,
                           resets=resets, **balances)


@bp.post("/withdrawals")
@admin_required
def withdraw():
    try:
        with closing(get_db_connection()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            user = signed_admin(conn)
            balances = current_balances(conn)
            available = balances["net_income"]
            # Reject stale forms (including a reset occurring in another session).
            cycle = balances["reset"]["reset_id"] if balances["reset"] else 0
            if int(request.form.get("cycle", "-1")) != cycle or int(request.form.get("expected_balance", "")) != available:
                raise ValueError("The balance or accounting cycle has changed. Review the new balance and try again.")
            mode = request.form.get("mode")
            if mode not in ("partial", "full"):
                raise ValueError("Choose partial or full withdrawal.")
            amount = available if mode == "full" else int(request.form.get("amount", ""))
            if not 0 < amount <= available:
                raise ValueError("Withdrawal must be a positive whole amount no greater than available net income.")
            conn.execute(
                "INSERT INTO boss_withdrawals(amount,signed_by,signer_name,note) VALUES(?,?,?,?)",
                (amount, user["user_id"], user["full_name"], request.form.get("note", "").strip())
            )
        flash(f"Signed withdrawal of UGX {amount:,} recorded.")
    except (ValueError, OverflowError) as error:
        flash(str(error) if str(error) else "Enter a valid whole amount.")
    except sqlite3.Error:
        flash("Withdrawal not saved. Please try again.")
    return redirect(url_for("finance.cash_management"))


@bp.post("/accounting-reset")
@admin_required
def reset():
    try:
        with closing(get_db_connection()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            user = signed_admin(conn)
            balances = current_balances(conn)
            if request.form.get("confirm") != "RESET":
                raise ValueError("Type RESET to confirm the new accounting cycle.")
            note = request.form.get("note", "").strip()
            if not note:
                raise ValueError("Enter a reason for the reset.")
            cycle = balances["reset"]["reset_id"] if balances["reset"] else 0
            if int(request.form.get("cycle", "-1")) != cycle:
                raise ValueError("The accounting cycle has already changed. Review the new balance.")
            # Check every displayed total, not only net income: sales and expenses
            # can change while net income remains the same.
            for key in ("income", "expenses", "cups", "withdrawals", "net_income"):
                if int(request.form.get("expected_" + key, "")) != balances[key]:
                    raise ValueError("The totals have changed. Review them before resetting.")
            # sqlite_sequence survives deletions and AUTOINCREMENT prevents ID reuse.
            cutoffs = [conn.execute("SELECT COALESCE((SELECT seq FROM sqlite_sequence WHERE name=?),0)",
                                    (table,)).fetchone()[0]
                       for table in ("milk_sales", "expenses", "boss_withdrawals")]
            conn.execute(
                """INSERT INTO accounting_resets(
                    sale_cutoff,expense_cutoff,withdrawal_cutoff,
                    closing_income,closing_expenses,closing_cups,closing_withdrawals,
                    closing_balance,reset_by,signer_name,note)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (*cutoffs, balances["income"], balances["expenses"], balances["cups"],
                 balances["withdrawals"], balances["net_income"], user["user_id"],
                 user["full_name"], note)
            )
        flash("New accounting cycle started. Previous records remain in reports.")
    except (ValueError, OverflowError) as error:
        flash(str(error) or "Invalid reset confirmation.")
    except sqlite3.Error:
        flash("Reset not saved. Please try again.")
    return redirect(url_for("finance.cash_management"))


# Only fixed table/column names are interpolated; IDs are bound parameters.
DELETE_TYPES = {
    "sale": ("milk_sales", "sale_id", "recorded_by", "milk_sales"),
    "price": ("milk_prices", "price_id", "set_by", "milk_prices"),
    "expense": ("expenses", "expense_id", "recorded_by", "farm.expenses"),
    "treatment": ("cow_treatments", "treatment_id", None, "farm.treatments"),
    "cow": ("cows", "cow_id", "registered_by", "farm.cows"),
    "user": ("users", "user_id", None, "users"),
    "withdrawal": ("boss_withdrawals", "withdrawal_id", None, "finance.cash_management"),
}


@bp.post("/entries/<kind>/<int:entry_id>/delete")
@login_required
def delete_entry(kind, entry_id):
    if kind not in DELETE_TYPES:
        abort(404)
    table, key, owner, endpoint = DELETE_TYPES[kind]
    admin = g.user["role"] == "admin"
    if kind in ("user", "withdrawal") and not admin:
        abort(403)
    try:
        with closing(get_db_connection()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(f"SELECT * FROM {table} WHERE {key}=?", (entry_id,)).fetchone()
            if row is None:
                flash("Entry no longer exists.")
                return redirect(url_for(endpoint))
            original_amount = None
            details = ""
            if kind == "treatment":
                expense = conn.execute("SELECT * FROM expenses WHERE expense_id=?", (row["expense_id"],)).fetchone()
                if not admin and expense["recorded_by"] != g.user["user_id"]:
                    abort(403)
                original_amount = expense["amount"]
                details = f"Treatment dated {expense['expense_date']}; associated expense #{expense['expense_id']}"
                # Treatment and its associated expense must disappear together.
                conn.execute("DELETE FROM cow_treatments WHERE treatment_id=?", (entry_id,))
                conn.execute("DELETE FROM expenses WHERE expense_id=?", (expense["expense_id"],))
            else:
                if not admin and (owner is None or row[owner] != g.user["user_id"]):
                    abort(403)
                if kind == "user" and entry_id == g.user["user_id"]:
                    raise ValueError("You cannot delete your own account.")
                if kind == "expense":
                    original_amount = row["amount"]
                    details = f"Expense dated {row['expense_date']}"
                    treatment = conn.execute("SELECT treatment_id FROM cow_treatments WHERE expense_id=?", (entry_id,)).fetchone()
                    if treatment:
                        details += f"; associated treatment #{treatment[0]}"
                    conn.execute("DELETE FROM cow_treatments WHERE expense_id=?", (entry_id,))
                elif kind == "sale":
                    original_amount = row["total_amount"]
                    details = f"Sale dated {row['sale_date']}; {row['cups_sold']} cups"
                elif kind == "price":
                    original_amount = row["price_per_cup"]
                    details = f"Price effective {row['effective_from']}"
                elif kind == "withdrawal":
                    original_amount = row["amount"]
                    details = f"Withdrawal on {row['withdrawal_date']}, originally signed by {row['signer_name']} at {row['signed_at']} UTC"
                conn.execute(f"DELETE FROM {table} WHERE {key}=?", (entry_id,))
            conn.execute("INSERT INTO entry_deletions(entry_type,entry_id,deleted_by,actor_name,original_amount,details) VALUES(?,?,?,?,?,?)",
                         (kind, entry_id, g.user["user_id"], g.user["full_name"], original_amount, details))
        flash("Entry deleted. Financial totals and reports have been updated.")
    except sqlite3.IntegrityError:
        flash("Cannot delete this entry because other records depend on it. Remove the related entries first.")
    except ValueError as error:
        flash(str(error))
    except sqlite3.OperationalError:
        flash("Deletion not saved. Please try again.")
    return redirect(url_for(endpoint))
