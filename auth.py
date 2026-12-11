
from functools import wraps
from contextlib import closing

from flask import (
    session,
    redirect,
    url_for,
    abort,
    g
)

from database import get_db_connection


# ==========================================
# LOGIN REQUIRED
# ==========================================

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        user_id = session.get("user_id")

        # Check whether the user is logged in

        if user_id is None:

            return redirect(url_for("login"))

        # Retrieve current user information

        with closing(get_db_connection()) as conn:

            user = conn.execute("""

                SELECT
                    user_id,
                    full_name,
                    username,
                    role,
                    is_active

                FROM users

                WHERE user_id = ?

            """, (user_id,)).fetchone()

        # Check whether the account exists
        # and is active

        if user is None or not user["is_active"]:

            session.clear()

            return redirect(url_for("login"))

        # Store current user information

        g.user = user

        return function(*args, **kwargs)

    return wrapper


# ==========================================
# ADMINISTRATOR REQUIRED
# ==========================================

def admin_required(function):

    @wraps(function)
    @login_required
    def wrapper(*args, **kwargs):

        # Only administrators can access
        # restricted functions

        if g.user["role"] != "admin":

            abort(403)

        return function(*args, **kwargs)

    return wrapper
