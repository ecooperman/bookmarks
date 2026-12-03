import os

HOST = "127.0.0.1"
PORT = 8110

# "local" (default, for `uvicorn app.main:app --reload` on a dev machine) or
# "production" (set once, droplet-wide, via systemd's DefaultEnvironment -
# see DEPLOYMENT.md - so every app inherits it with no per-service config).
# Drives which shared-assets host the app's templates point at, so
# switching between local iteration and the real deploy never means
# hand-editing a URL and remembering to revert it.
ENV = os.environ.get("APP_ENV", "local")
SHARED_ASSETS_BASE = "https://static.evancooperman.com" if ENV == "production" else "http://127.0.0.1:8070"

# --- who is signed in (see app/access.py) -----------------------------------
# There is no login form here. The person signs in on the dashboard (Auth0), which
# sets a session cookie on .evancooperman.com; shared_python.accounts_gate checks it on
# every request. The sign-in settings (OIDC_*) live in the shared secrets file every app
# reads (/etc/personal-apps/shared.env, see DEPLOYMENT.md and shared_python/settings.py),
# never in this repo.

# Locally there is no sign-in in front of the app, so every request is treated as coming
# from this address; a `dev_user` cookie plays someone else (handy for testing isolation).
# Never used in production.
DEV_USER_EMAIL = os.environ.get("DEV_USER_EMAIL", "dev@localhost.test").strip().lower()

# Emails (comma-separated, from the shared secrets file on the droplet) that are administrators:
# they always have an account here, and are the only people who do until you add a Users page
# (see README, "Accounts"). Locally the dev user is one.
ADMIN_EMAILS = {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}
if ENV != "production":
    ADMIN_EMAILS.add(DEV_USER_EMAIL)
