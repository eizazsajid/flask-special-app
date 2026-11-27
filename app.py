"""Special App — Flask signup / login / dashboard.

Run: set FLASK_SECRET_KEY, create the database once with
``python create_db.py``, then ``python app.py`` (or ``gunicorn app:app``).
"""
from flask import Flask, render_template, request, redirect, url_for, session, g, flash
import sqlite3
import random
import smtplib
from email.message import EmailMessage
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.security import generate_password_hash, check_password_hash
import os

app = Flask(__name__)

# Bug #5 (fixed): the secret key must be stable across restarts, otherwise
# every restart invalidates all sessions and logs everyone out.
# It comes from the environment only — no key is hard-coded here.
_secret_key = os.environ.get("FLASK_SECRET_KEY")
if not _secret_key:
    raise RuntimeError(
        "FLASK_SECRET_KEY is not set. Set it before starting the app, e.g.:\n"
        "  export FLASK_SECRET_KEY='<a long random secret>'\n"
        "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
    )
app.secret_key = _secret_key

# Database path: "users.db" next to this file by default.
# USERS_DB_PATH may override it (used by tests so no real DB is touched).
DB_PATH = os.environ.get(
    "USERS_DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "users.db"),
)


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def ensure_db():
    """Create the users table if missing; add the email column to an
    older database that was created before email existed."""
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        ''')
        cols = [row[1] for row in cur.execute("PRAGMA table_info(users)")]
        if "email" not in cols:
            cur.execute("ALTER TABLE users ADD COLUMN email TEXT UNIQUE")
        conn.commit()
    finally:
        conn.close()


def get_user_by_username(username):
    cur = get_db().execute("SELECT * FROM users WHERE username = ?", (username,))
    row = cur.fetchone()
    cur.close()
    return row


def get_user_by_email(email):
    cur = get_db().execute("SELECT * FROM users WHERE email = ?", (email,))
    row = cur.fetchone()
    cur.close()
    return row


def _form_value(name):
    """Bug #8 (fixed): safe form access — a missing field returns ''
    instead of crashing with AttributeError on .strip() of None."""
    return (request.form.get(name) or "").strip()


# --- Password reset (token-based, emailed link) ---
# Tokens are signed with the app secret (same secret as sessions) and
# expire after RESET_TOKEN_MAX_AGE seconds. itsdangerous ships with
# Flask, so this adds no new dependency.
RESET_TOKEN_MAX_AGE = 3600  # 1 hour


def _reset_serializer():
    return URLSafeTimedSerializer(app.secret_key, salt="password-reset")


def _make_reset_token(email):
    return _reset_serializer().dumps(email)


def _verify_reset_token(token):
    """Return the email the token was made for, or None if the token is
    tampered with, malformed, or expired. Never raises."""
    try:
        return _reset_serializer().loads(token, max_age=RESET_TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None


def _mail_settings():
    """SMTP settings from the environment only. Returns None when mail
    is not configured (MAIL_SERVER unset) — the app then says so
    honestly instead of pretending a reset email was sent."""
    server = os.environ.get("MAIL_SERVER")
    if not server:
        return None
    try:
        port = int(os.environ.get("MAIL_PORT", "587"))
    except ValueError:
        port = 587
    return {
        "server": server,
        "port": port,
        "username": os.environ.get("MAIL_USERNAME") or "",
        # MAIL_PASSWORD is read here only to log in to the SMTP server.
        # It is never printed, logged, or shown anywhere.
        "password": os.environ.get("MAIL_PASSWORD") or "",
        "use_tls": os.environ.get("MAIL_USE_TLS", "true").lower()
        in ("1", "true", "yes"),
    }


def _send_reset_email(to_email, reset_url):
    """Send the reset link by SMTP. Returns True on success, False on
    any failure (unreachable server, bad credentials, ...). The reset
    link is NEVER returned to the caller or shown on screen — it only
    ever goes out in the email."""
    settings = _mail_settings()
    if settings is None:
        return False
    msg = EmailMessage()
    msg["Subject"] = "Reset your Special App password"
    msg["From"] = settings["username"] or "noreply@localhost"
    msg["To"] = to_email
    msg.set_content(
        "Hello,\n\n"
        "You asked to reset your Special App password. Click the link "
        "below to choose a new one. The link expires in 1 hour.\n\n"
        f"{reset_url}\n\n"
        "If you did not ask for this, just ignore this email — your "
        "password will not change.\n"
    )
    try:
        smtp = smtplib.SMTP(settings["server"], settings["port"], timeout=10)
        try:
            if settings["use_tls"]:
                smtp.starttls()
            if settings["username"]:
                smtp.login(settings["username"], settings["password"])
            smtp.send_message(msg)
        finally:
            try:
                smtp.quit()
            except Exception:
                pass
        return True
    except Exception:
        return False


@app.route("/")
def index():
    if 'user' in session:
        return redirect(url_for('dashboard'))
    return render_template("index.html")


# SIGNUP
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = _form_value("username")
        email = _form_value("email")
        password = _form_value("password")
        if not username or not email or not password:
            flash("Please provide username, email and password.", "error")
            return redirect(url_for("signup"))
        if "@" not in email or "." not in email.split("@")[-1]:
            flash("Please enter a valid email address.", "error")
            return redirect(url_for("signup"))
        if get_user_by_username(username):
            flash("Username already taken. Try another.", "error")
            return redirect(url_for("signup"))
        if get_user_by_email(email):
            flash("An account with that email already exists.", "error")
            return redirect(url_for("signup"))
        hashed = generate_password_hash(password)
        db = get_db()
        try:
            db.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                (username, email, hashed),
            )
            db.commit()
        except sqlite3.IntegrityError:
            flash("Username or email already taken. Try another.", "error")
            return redirect(url_for("signup"))
        flash("Account created! Please login.", "success")
        return redirect(url_for("login"))
    return render_template("signup.html")


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = _form_value("username")
        password = _form_value("password")
        if not username or not password:
            flash("Please provide username and password.", "error")
            return redirect(url_for("login"))
        user = get_user_by_username(username)
        if user and check_password_hash(user["password"], password):
            session['user'] = {"id": user["id"], "username": user["username"]}
            flash(f"Welcome back, {username}!", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid credentials. Try again.", "error")
            return redirect(url_for("login"))
    return render_template("login.html")


# LOGOUT
@app.route("/logout")
def logout():
    session.pop("user", None)
    flash("Logged out.", "success")
    return redirect(url_for("index"))


# DASHBOARD - protected
@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if 'user' not in session:
        flash("Please login to access dashboard.", "error")
        return redirect(url_for("login"))

    username = session['user']['username']
    message = ""
    if request.method == "POST":
        name = _form_value("name") or username
        msgs = [
            f"{name}, you're amazing! ✨",
            f"{name}, today will be a special day for you 😊",
            f"{name}, keep shining bright 💛",
            f"{name}, someone is thinking about you 😉",
            f"{name}, you're stronger than you think! 💫",
            f"{name}, a sweet surprise is heading your way! 🎁",
            f"{name}, keep smiling — it suits you! 😄"
        ]
        message = random.choice(msgs)
    return render_template("dashboard.html", username=username, message=message)


# FORGOT PASSWORD — Bug #1 (fixed): this route used to sit AFTER
# app.run(...) so it never registered (404), and it queried a
# non-existent "email" column. It is now before app.run, and the
# users table really has an email column (see create_db.py / ensure_db).
# Both /forgot-password and /forgot_password work.
# Reset flow: if mail is configured (MAIL_SERVER set), a signed,
# 1-hour reset link is emailed. If mail is NOT configured, the page
# says so honestly. The reset link is NEVER shown on screen — showing
# it would let anyone reset anyone's password.
@app.route('/forgot-password', methods=['GET', 'POST'])
@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = _form_value('email')
        if not email:
            flash("Please enter your email address.", "error")
            return render_template('forgot_password.html')
        user = get_user_by_email(email)
        if user:
            if _mail_settings() is None:
                flash(
                    "Account found. Email sending is not set up yet, so no reset "
                    "link was sent — please contact the site admin to reset your password.",
                    "success",
                )
            else:
                token = _make_reset_token(email)
                reset_url = url_for("reset_password", token=token, _external=True)
                if _send_reset_email(email, reset_url):
                    flash(
                        "A password reset link has been sent to your email. "
                        "It expires in 1 hour.",
                        "success",
                    )
                else:
                    flash(
                        "We couldn't send the reset email right now — the mail "
                        "server could not be reached. Please try again later or "
                        "contact the site admin.",
                        "error",
                    )
        else:
            flash("No account found for that email.", "error")
    return render_template('forgot_password.html')


# RESET PASSWORD — opens from the emailed link. The token is checked
# (signature + 1-hour expiry) before any password change; a tampered
# or expired token shows a clean error page, never a crash.
@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    email = _verify_reset_token(token)
    if email is None:
        flash(
            "That reset link is invalid or has expired. "
            "Please request a new one.",
            "error",
        )
        return render_template('reset_password.html', valid=False)
    if request.method == 'POST':
        password = _form_value('password')
        confirm = _form_value('confirm_password')
        if not password or not confirm:
            flash("Please enter and confirm your new password.", "error")
            return render_template('reset_password.html', valid=True)
        if password != confirm:
            flash("The two passwords do not match.", "error")
            return render_template('reset_password.html', valid=True)
        user = get_user_by_email(email)
        if not user:
            flash(
                "That reset link is no longer valid — the account no "
                "longer exists. Please request a new one.",
                "error",
            )
            return render_template('reset_password.html', valid=False)
        db = get_db()
        db.execute(
            "UPDATE users SET password = ? WHERE email = ?",
            (generate_password_hash(password), email),
        )
        db.commit()
        flash("Your password has been reset. Please log in.", "success")
        return redirect(url_for("login"))
    return render_template('reset_password.html', valid=True)


if __name__ == "__main__":
    # Bug #6 (fixed): debug was True. Debug mode must stay OFF in any
    # shared/deployed run (it exposes an interactive debugger).
    ensure_db()
    if not os.path.exists(DB_PATH):
        print("Database not found. Run create_db.py first.")
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
