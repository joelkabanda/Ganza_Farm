
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    g,
    abort
)

from contextlib import closing

from database import get_db_connection, BASE_DIR

from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)

from auth import login_required, admin_required
from finance import current_balances

import secrets
import sqlite3
import hmac

from datetime import timedelta, date


# ==========================================
# APPLICATION CONFIGURATION
# ==========================================

app = Flask(__name__)

# Generate and maintain a secret key

key_file = BASE_DIR / ".secret_key"

if not key_file.exists():

    key_file.write_text(
        secrets.token_hex(32),
        encoding="utf-8"
    )

app.secret_key = key_file.read_text(
    encoding="utf-8"
).strip()


# Session configuration

app.config.update(

    SESSION_COOKIE_HTTPONLY=True,

    SESSION_COOKIE_SAMESITE="Lax",

    PERMANENT_SESSION_LIFETIME=timedelta(hours=8)

)


# ==========================================
# CSRF SECURITY
# ==========================================

@app.context_processor
def inject_csrf_token():

    if "csrf_token" not in session:

        session["csrf_token"] = secrets.token_hex(32)

    return {
        "csrf_token": session["csrf_token"]
    }


@app.before_request
def protect_forms():

    if request.method == "POST":

        expected = session.get("csrf_token", "")

        supplied = request.form.get("csrf_token", "")

        if not expected or not hmac.compare_digest(
            expected,
            supplied
        ):

            abort(400)


# ==========================================
# CREATE ACCOUNT
# ==========================================

def local_admin_setup_allowed(conn):
    # Only allow first-administrator setup on the host computer, not over Wi-Fi.
    if request.remote_addr not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
        return False
    if request.host not in ("localhost", "127.0.0.1", "[::1]") and not request.host.startswith(("localhost:", "127.0.0.1:", "[::1]:")):
        return False
    if request.headers.get("Forwarded") or request.headers.get("X-Forwarded-For"):
        return False
    return conn.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone() is None


@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        full_name = request.form.get(
            "full_name", ""
        ).strip()

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        confirm_password = request.form.get(
            "confirm_password", ""
        )

        role = request.form.get("role", "attendant")

        # Validate registration information

        if role not in ("admin", "attendant"):
            flash("Invalid account type.")

        elif not full_name or not username or not password:

            flash("All fields are required.")

        elif len(password) < 6:

            flash(
                "Password must have at least 6 characters."
            )

        elif password != confirm_password:

            flash("Passwords do not match.")

        else:

            try:

                password_hash = generate_password_hash(
                    password
                )

                with closing(
                    get_db_connection()
                ) as conn:

                    with conn:
                        # Serialize setup with other registration/user creation
                        # requests, and recheck eligibility inside the write lock.
                        conn.execute("BEGIN IMMEDIATE")
                        if role == "admin" and not local_admin_setup_allowed(conn):
                            flash("Administrator setup is available only on the host computer and only when no administrator account exists.")
                            return redirect(url_for("register"))

                        conn.execute("""
                            INSERT INTO users
                            (
                                full_name,
                                username,
                                password_hash,
                                role,
                                is_active
                            )

                            VALUES (
                                ?, ?, ?, ?, 1
                            )

                        """, (
                            full_name,
                            username,
                            password_hash,
                            role
                        ))

                flash(
                    "Account created successfully. "
                    "You can now log in."
                )

                return redirect(url_for("login"))

            except sqlite3.IntegrityError:

                flash("Username already exists.")

            except sqlite3.OperationalError:
                app.logger.exception("Database write failed")
                flash("Database temporarily unavailable. Please try again.")

    with closing(get_db_connection()) as conn:
        # Use a single read snapshot for the selector and its explanation.
        conn.execute("BEGIN")
        admin_exists = conn.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone() is not None
        can_create_admin = not admin_exists and local_admin_setup_allowed(conn)

    return render_template("register.html", can_create_admin=can_create_admin, admin_exists=admin_exists)


# ==========================================
# LOGIN
# ==========================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        # Retrieve user from database

        with closing(
            get_db_connection()
        ) as conn:

            user = conn.execute("""

                SELECT *
                FROM users
                WHERE username = ?

            """, (username,)).fetchone()

        # Validate user credentials

        if (
            user is not None

            and user["is_active"]

            and check_password_hash(
                user["password_hash"],
                password
            )
        ):

            session.clear()

            session["user_id"] = user["user_id"]

            session.permanent = True

            return redirect(url_for("dashboard"))

        flash("Invalid username or password.")

    return render_template("login.html")


# ==========================================
# LOGOUT
# ==========================================

@app.route("/logout", methods=["POST"])
@login_required
def logout():

    session.clear()

    return redirect(url_for("login"))


# ==========================================
# FARM DASHBOARD
# ==========================================

@app.route("/")
@login_required
def dashboard():

    with closing(
        get_db_connection()
    ) as conn:

        conn.execute("BEGIN")
        balances = current_balances(conn)

        # Total active cows

        cows = conn.execute("""

            SELECT COUNT(*)
            FROM cows
            WHERE status = 'active'

        """).fetchone()[0]


        # Current milk price

        price = conn.execute("""

            SELECT price_per_cup
            FROM milk_prices

            WHERE effective_from <=
                  date('now', 'localtime')

            ORDER BY effective_from DESC

            LIMIT 1

        """).fetchone()




        # Retrieve recent milk sales

        recent_sales = conn.execute("""

            SELECT
                sale_date,
                cups_sold,
                unit_price,
                total_amount

            FROM milk_sales

            ORDER BY sale_date DESC,
                     sale_id DESC

            LIMIT 5

        """).fetchall()


        chart = conn.execute("SELECT * FROM v_financial_report WHERE transaction_date BETWEEN date('now','localtime','-29 days') AND date('now','localtime') ORDER BY transaction_date").fetchall()

    return render_template(

        "dashboard.html",
        chart=chart,

        **balances,

        cows=cows,

        price=price[0] if price else None,

        recent_sales=recent_sales

    )


# ==========================================
# USER MANAGEMENT - ADMINISTRATOR ONLY
# ==========================================

@app.route("/users", methods=["GET", "POST"])
@admin_required
def users():

    if request.method == "POST":

        full_name = request.form.get(
            "full_name", ""
        ).strip()

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        role = request.form.get(
            "role", ""
        )

        # Validate information

        if not full_name or not username:

            flash("All fields are required.")

        elif len(password) < 6:

            flash(
                "Password must have at least 6 characters."
            )

        elif role not in ("admin", "attendant"):

            flash("Invalid user role.")

        else:

            try:

                password_hash = generate_password_hash(
                    password
                )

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

                            VALUES (?, ?, ?, ?, 1)

                        """, (

                            full_name,

                            username,

                            password_hash,

                            role

                        ))

                flash("User created successfully.")

            except sqlite3.IntegrityError:

                flash("Username already exists.")

            except sqlite3.OperationalError:
                app.logger.exception("Database write failed")
                flash("Database temporarily unavailable. Please try again.")

        return redirect(url_for("users"))


    # Retrieve all registered users

    with closing(
        get_db_connection()
    ) as conn:

        all_users = conn.execute("""

            SELECT
                user_id,
                full_name,
                username,
                role,
                is_active

            FROM users

            ORDER BY user_id

        """).fetchall()


    return render_template(

        "users.html",

        users=all_users

    )


# ==========================================
# START APPLICATION
# ==========================================

@app.route('/milk-prices', methods=['GET','POST'])
@login_required
def milk_prices():
    today = date.today().isoformat()
    if request.method == 'POST':
        try:
            price = int(request.form['price_per_cup'])
            effective = date.fromisoformat(request.form['effective_from']).isoformat()
            if not 1 <= price <= 1000000000:
                raise ValueError
            with closing(get_db_connection()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                if conn.execute('SELECT 1 FROM milk_sales WHERE sale_date >= ? LIMIT 1',(effective,)).fetchone():
                    flash('Choose a date later than existing sales.')
                    return redirect(url_for('milk_prices'))
                conn.execute('INSERT INTO milk_prices(price_per_cup,effective_from,set_by) VALUES (?,?,?)',(price,effective,g.user['user_id']))
            flash('Milk price saved.')
        except (ValueError, KeyError):
            flash('Enter a valid price and date.')
        except sqlite3.IntegrityError:
            flash('A price already exists for this date or the record is invalid.')
        except sqlite3.OperationalError:
            app.logger.exception('Price write failed')
            flash('Database temporarily unavailable.')
        return redirect(url_for('milk_prices'))
    with closing(get_db_connection()) as conn:
        prices = conn.execute('SELECT p.*, u.full_name AS recorded_by FROM milk_prices p JOIN users u ON p.set_by=u.user_id ORDER BY effective_from DESC').fetchall()
    current = next((p for p in prices if p['effective_from'] <= today),None)
    return render_template('milk_prices.html',prices=prices,current=current,today=today)

@app.route('/milk-sales', methods=['GET','POST'])
@login_required
def milk_sales():
    today = date.today().isoformat()
    if request.method == 'POST':
        try:
            cups = int(request.form['cups_sold'])
            day = date.fromisoformat(request.form['sale_date']).isoformat()
            if not 1 <= cups <= 1000000 or day > today:
                raise ValueError
            with closing(get_db_connection()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                price = conn.execute('SELECT * FROM milk_prices WHERE effective_from <= ? ORDER BY effective_from DESC LIMIT 1',(day,)).fetchone()
                if price is None:
                    flash('No milk price for this date.')
                    return redirect(url_for('milk_sales'))
                conn.execute('INSERT INTO milk_sales(sale_date,price_id,cups_sold,unit_price,recorded_by) VALUES (?,?,?,?,?)',(day,price['price_id'],cups,price['price_per_cup'],g.user['user_id']))
            flash(f"Milk sale saved. Total: UGX {cups * price['price_per_cup']:,}")
        except (ValueError, KeyError):
            flash('Enter a valid date and positive whole number of cups.')
        except sqlite3.IntegrityError:
            flash('Invalid sale information.')
        except sqlite3.OperationalError:
            app.logger.exception('Sale write failed')
            flash('Database temporarily unavailable.')
        return redirect(url_for('milk_sales'))
    with closing(get_db_connection()) as conn:
        prices = [dict(p) for p in conn.execute('SELECT effective_from,price_per_cup FROM milk_prices ORDER BY effective_from DESC')]
        sales = conn.execute('SELECT v.*, s.recorded_by AS owner_id FROM v_milk_sales v JOIN milk_sales s USING(sale_id) ORDER BY v.sale_date DESC,v.sale_id DESC').fetchall()
        reset = current_balances(conn)['reset']
        cutoff = reset['sale_cutoff'] if reset else 0
        summary = conn.execute('SELECT COALESCE(SUM(cups_sold),0) AS cups, COALESCE(SUM(total_amount),0) AS income FROM milk_sales WHERE sale_date=? AND sale_id>?',(today,cutoff)).fetchone()
    return render_template('milk_sales.html',prices=prices,sales=sales,today=today,summary=summary)

from modules import bp
app.register_blueprint(bp)
from finance import bp as finance_bp
app.register_blueprint(finance_bp)

if __name__ == "__main__":

    app.run(

        host="127.0.0.1",

        port=5000,

        debug=False

    )
