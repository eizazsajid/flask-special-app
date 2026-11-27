# Special App (Flask signup / login / dashboard)

Run it with: set a secret key with `export FLASK_SECRET_KEY='<a long random secret>'` (generate one with `python -c "import secrets; print(secrets.token_hex(32))"`), then `pip install -r requirements.txt`, `python create_db.py` once to create users.db, and `python app.py` (or `gunicorn app:app`, as in the Procfile) — then open http://127.0.0.1:5000, sign up with a username, email and password, and log in.

## Environment variables

| Variable | Required | What it does |
|---|---|---|
| `FLASK_SECRET_KEY` | Yes | Secret key for sessions and password-reset tokens. The app refuses to start without it. |
| `PORT` | No | Port to listen on (default `5000`). |
| `USERS_DB_PATH` | No | Path to the users database (default `users.db` next to `app.py`). |
| `MAIL_SERVER` | No | SMTP server host for password-reset emails, e.g. `smtp.gmail.com`. If unset, no reset email is sent and the forgot-password page says so honestly. |
| `MAIL_PORT` | No | SMTP port (default `587`). |
| `MAIL_USERNAME` | No | SMTP login username (also used as the sender address). |
| `MAIL_PASSWORD` | No | SMTP login password / app password. |
| `MAIL_USE_TLS` | No | Use STARTTLS (`true`/`1`/`yes`, default `true`; set to `false` for plain SMTP). |

## Password reset — how it works

1. On the login page, click "Forgot Password?" (or open `/forgot-password` — `/forgot_password` works too) and enter the email you signed up with.
2. If mail is configured (`MAIL_SERVER` set), the app emails you a reset link. The link is a signed token made with `itsdangerous` (ships with Flask — no extra dependency) and **expires after 1 hour**. If mail is not configured, the page says so honestly and no link is sent — and the link is **never shown on screen**, because anyone seeing it could reset that account's password.
3. The link opens `/reset-password/<token>`, where you set a new password. A tampered or expired link shows a clean error page instead of crashing.
4. After the password is changed you are sent back to the login page.

Note: accounts created before the email field existed have no email on record, so forgot-password cannot find them until an email is added for them. New signups always have an email.
