"""Tests run against a throwaway SQLite file built by the real migrations, so
they exercise the schema the app actually ships with. DATABASE_URL must be set
(and the schema built) before app.main is imported."""
import os
import tempfile
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parent.parent
_db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_db_file.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_db_file.name}"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

_cfg = Config(str(ROOT / "alembic.ini"))
_cfg.set_main_option("script_location", str(ROOT / "migrations"))
command.upgrade(_cfg, "head")

from fastapi.testclient import TestClient  # noqa: E402
from shared_python import auth, owned  # noqa: E402
from shared_python import settings as shared_settings  # noqa: E402

from app import config, models  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

ISSUER = "https://login.example.com"
CLIENT = "client-123"
FRONT = "https://dashboard.example.org"
ALICE = "alice@example.com"
BOB = "bob@example.com"


def pytest_sessionfinish(session, exitstatus):
    os.unlink(_db_file.name)


@pytest.fixture(autouse=True)
def clean_db():
    """Empty every table, then give the dev user (an administrator locally) an account and run the test inside THEIR
    scope: the app keeps every person's data private, so even a test's own database calls belong to someone."""
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    with owned.unscoped(), SessionLocal() as session:
        dev = models.User(email=config.DEV_USER_EMAIL)
        session.add(dev)
        session.commit()
        dev_id = dev.id
    with owned.scope(dev_id):
        yield


@pytest.fixture(autouse=True)
def forget_last_seen():
    """Who was recorded as last seen is remembered in memory for an hour; the tests empty the database between them but keep ids."""
    from app import access

    access.seen.reset()


@pytest.fixture(autouse=True)
def _local_sign_in(monkeypatch):
    """Whatever sign-in settings the developer's shell has, tests start local, with the dev user as the administrator."""
    for name in (
        "CF_TEAM_DOMAIN", "CF_ACCESS_AUD", "OIDC_ISSUER", "OIDC_JWKS_URL", "OIDC_AUDIENCE", "OIDC_COOKIE", "OIDC_CLIENT_ID",
        "OIDC_CLIENT_SECRET", "OIDC_COOKIE_DOMAIN", "OIDC_RETURN_HOSTS", "OIDC_LOGIN_URL", "OIDC_LOGOUT_RETURN_PATH",
    ):
        monkeypatch.setattr(shared_settings, name, None)
    monkeypatch.setattr(shared_settings, "ENV", "local")


@pytest.fixture()
def client():
    """Signed in as the dev user (an administrator), the way the app runs locally."""
    return TestClient(app)


@pytest.fixture(scope="module")
def key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture()
def production(monkeypatch, key):
    """Production sign-in rules, with the dashboard's session cookie checked against a key the tests hold."""
    monkeypatch.setattr(shared_settings, "ENV", "production")
    monkeypatch.setattr(config, "ADMIN_EMAILS", {ALICE, BOB})
    monkeypatch.setattr(shared_settings, "OIDC_ISSUER", ISSUER)
    monkeypatch.setattr(shared_settings, "OIDC_AUDIENCE", CLIENT)
    monkeypatch.setattr(shared_settings, "OIDC_LOGIN_URL", FRONT + "/auth/login")
    monkeypatch.setattr(auth, "_oidc_signing_key", lambda _t: key.public_key())


@pytest.fixture()
def person(key, production):
    """`person("someone@example.com")` is a client signed in as that email, with the dashboard's session cookie.
    Use it to play two people against the app when you test that neither can reach the other's rows."""

    def make(email):
        claims = {"iss": ISSUER, "aud": CLIENT, "exp": int(time.time()) + 300, "email": email, "email_verified": True}
        c = TestClient(app, base_url="https://app.example.org", follow_redirects=False)
        c.cookies.set("oidc_session", jwt.encode(claims, key, algorithm="RS256"))
        return c

    return make
