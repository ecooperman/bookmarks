"""Who may use this app, and whose data they see.

Several people can have an account, each with completely private data. Default-deny: signing in is not enough. An administrator
(ADMIN_EMAILS) always has an account, made on their first sign-in. Anyone else has one only if an administrator let them in (the
dashboard's Users page, which calls app/routers/users.py) and has not since removed them.

shared_python.accounts_gate wraps the WHOLE app: every page, API route and file refuses anyone without an account, and runs
each request inside that person's scope, so every database read and write is filtered to them below the routes' own code
(shared_python.owned). Nothing is public, and nothing calls this app machine-to-machine (add a `service_account` here only if
something on the droplet must, as trip-planning's plan picker does)."""
from typing import Union

from shared_python import accounts_gate, usage
from shared_python.accounts_gate import Account

from . import config, crud, models
from .database import SessionLocal

PUBLIC_PATHS = ()
seen = usage.LastSeen(SessionLocal, app="bookmarks")  # when each person was last here, for the dashboard's stats pages


def account_for(email: str) -> Union[Account, str]:
    """This person's account in the app: administrators always have one (made on first sign-in); anyone else only if an
    administrator let them in and has not since removed them."""
    is_admin = email in config.ADMIN_EMAILS
    with SessionLocal() as db:
        user = crud.get_user_by_email(db, email)
        if user is None:
            if not is_admin:
                return "none"
            user = crud.get_or_create_user(db, email)
        if user.status != models.USER_ACTIVE and not is_admin:
            return "removed"
        return Account(id=user.id, email=user.email, is_admin=is_admin)


def install(app) -> None:
    accounts_gate.install(
        app,
        account_for=account_for,
        dev_user_email=config.DEV_USER_EMAIL,
        public_paths=PUBLIC_PATHS,
        seen=seen,
    )
