# FIXES.md — what was fixed in this copy (vs. the original flask-special-app)

All fixes were verified in the source files before changing them. Working parts
were kept as-is: the basic signup / login / dashboard flow, the templates and
styling, and password hashing with Werkzeug.

## Fixes

10. **Real password reset (token-based, emailed link)** — forgot-password now
    sends a real reset link when mail is configured, instead of only saying
    email isn't set up. The link carries a signed, 1-hour-expiry token made
    with `itsdangerous.URLSafeTimedSerializer` (ships with Flask, so no new
    dependency was added) using the app secret with salt `"password-reset"`.
    New route `/reset-password/<token>` (GET shows the new-password form,
    POST changes the password); tampered, malformed or expired tokens are
    rejected with a clean error page, never a crash (`templates/reset_password.html`,
    `app.py`). SMTP is configured only through env vars — `MAIL_SERVER`,
    `MAIL_PORT` (default 587), `MAIL_USERNAME`, `MAIL_PASSWORD`,
    `MAIL_USE_TLS` (default true) — and a mail failure (unreachable server,
    bad credentials) gives an honest error flash, not a crash. The reset
    link is NEVER shown on screen or in any response, even when mail is not
    configured — showing it would let anyone reset anyone's password.
    If `MAIL_SERVER` is unset, the old honest "email sending is not set up
    yet" message is kept exactly as before. Signup, login, dashboard and
    both forgot-password URLs are unchanged.

## Also improved (small, safe)

1. **Forgot-password route never registered (404) + queried a non-existent column**
   — In the original, `forgot_password` was defined *after* `app.run(...)`, so it
   never registered, and it queried `users.email`, a column the `users` table did
   not have. Fixed: the route is now defined before `app.run`, and the `users`
   table really has an `email` column (added in `create_db.py`, and `app.py`
   `ensure_db()` adds it to an older database too). Both `/forgot-password` and
   `/forgot_password` work.
2. **Login page "Forgot Password?" link pointed at the dashboard** — now points
   to `url_for('forgot_password')` (`templates/login.html`).
3. **Forgot-password page was a bare 5-line fragment** — rebuilt as a full page
   matching the other templates (doctype, stylesheet, favicon, card layout,
   flash messages, back-to-login / signup links) (`templates/forgot_password.html`).
4. **Signup had no email field** — added an email input to the signup form, with
   basic format validation, duplicate-email check, and storage in the new `email`
   column (`templates/signup.html`, `app.py` signup route, `create_db.py`).
5. **Secret key changed on every restart** — `os.urandom(24)` logged all users out
   on restart. Fixed: the key now comes from the `FLASK_SECRET_KEY` environment
   variable, and the app refuses to start with a clear error message if it is
   not set. No key value is hard-coded anywhere in this copy.
6. **`debug=True`** — changed to `debug=False` in `app.run(...)`.
7. **Hard-coded test account in `create_db.py`** — removed entirely. `create_db.py`
   now only creates the table; it creates no user and no known password. (The
   password value from the original is not reproduced anywhere in this copy.)
8. **`.strip()` crash on missing form fields** — `request.form.get("username").strip()`
   raised `AttributeError` (HTTP 500) when a field was missing. All form access
   now goes through a `_form_value()` helper that returns `""` for a missing field,
   so a missing field gives a clean flash error instead of a crash. The old
   `request.form['email']` direct access in forgot-password is fixed the same way.
9. **Other broken links / routes checked** — all `url_for(...)` links in every
   template were checked against the routes in `app.py`: index, signup, login,
   logout, dashboard and forgot_password all resolve. Two extra silent bugs found
   and fixed in the same pass: the "Welcome back" / "Logged out" flash messages
   were never visible, because `index.html` and `dashboard.html` had no flash
   block — both now display flashed messages like the login/signup pages.
   `requirements.txt` was verified complete (Flask + gunicorn) and kept unchanged.
   The `Procfile` (`web: gunicorn app:app`) was verified correct and kept unchanged.

## Also improved (small, safe)

- `app.py` now creates/migrates the database schema on startup (`ensure_db()`),
  instead of only printing "Database not found" and then crashing on the first
  query against a missing table.
- `app.py` honours `PORT` (default 5000) and `USERS_DB_PATH` environment variables,
  so tests can run on another port / database without touching the real one.
- Signup now catches a duplicate username/email race (`IntegrityError`) cleanly.

## Still open / not fixed here

- **No mail credentials are set, so reset emails still can't actually send.**
  The code is complete, but the owner must set `MAIL_SERVER`, `MAIL_PORT`,
  `MAIL_USERNAME`, `MAIL_PASSWORD` and `MAIL_USE_TLS` (see README.md) for a
  real mailbox — e.g. Gmail's SMTP server with an app password — before any
  reset link is emailed. Until then the app keeps saying honestly that email
  sending is not set up, and never shows a reset link on screen.
- **Existing users have no email on record.** An old database created before this
  fix has `email` empty for existing accounts, so forgot-password cannot find
  them until they re-register or an email is added for them. New signups are fine.
- **users.db is already committed in the public repo's git history.** That
  database file (containing password hashes) is in the history of the public
  `flask-special-app` repository, and fixing it from here is impossible: the user
  must either rewrite that repo's history (e.g. with `git filter-repo` / BFG and
  a force-push, which rewrites every clone) or delete and recreate the repo.
  Do NOT just delete the file in a new commit — it would stay in history.
  After the history is cleaned, every user should also change their password,
  since the old hashes were public.
- **No rate limiting / CAPTCHA on login/signup.** Fine for a learning project;
  add Flask-Limiter before putting it on the open internet.
