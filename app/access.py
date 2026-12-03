"""Who may use this app, and whose data they see.

As scaffolded, ONLY administrators (ADMIN_EMAILS) have an account: nobody else can be let in, and anyone else who signs in is
refused. An administrator's account is made on their first sign-in. That is the safe default for a private tool; to let other
people in, scaffold with `--with-members` (see README, "Accounts"): it adds `status` handling here and a Users router.

shared_python.accounts_gate wraps the WHOLE app: every page, API route and file refuses anyone without an account, and runs
each request inside that person's scope, so every database read and write is filtered to them below the routes' own code
(shared_python.owned). Nothing is public, and nothing calls this app machine-to-machine (add a `service_account` here only if
something on the droplet must, as trip-planning's plan picker does)."""
from typing import Union

from shared_python import accounts_gate, usage
from shared_python.accounts_gate import Account

from . import config, crud
from .database import SessionLocal

PUBLIC_PATHS = ()
seen = usage.LastSeen(SessionLocal, app="bookmarks")  # when each person was last here, for the dashboard's stats pages


def account_for(email: str) -> Union[Account, str]:
    """This person's account in the app: administrators always have one (made on first sign-in); anyone else has none."""
    if email not in config.ADMIN_EMAILS:
        return "none"
    with SessionLocal() as db:
        user = crud.get_or_create_user(db, email)
        return Account(id=user.id, email=user.email, is_admin=True)


def install(app) -> None:
    accounts_gate.install(
        app,
        account_for=account_for,
        dev_user_email=config.DEV_USER_EMAIL,
        public_paths=PUBLIC_PATHS,
        seen=seen,
    )
