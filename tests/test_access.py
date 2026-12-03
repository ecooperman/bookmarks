"""Who can reach the app. Only administrators have an account as scaffolded. In production sign-in is the dashboard's
session cookie (OIDC): signed out is sent to sign in, signed in but not an administrator is refused, an administrator gets
an account on first sign-in.

When you add tables, add a test here that plays two administrators against every route that touches them (the `person`
fixture in conftest.py) and checks each is refused the other's rows - the one bug that leaks data between people."""
import re

from fastapi.testclient import TestClient

from app import config, models
from app.database import SessionLocal
from app.main import app
from shared_python import owned

from tests.conftest import ALICE, BOB

STRANGER = "stranger@example.com"


def every_route():
    for shown, operations in app.openapi()["paths"].items():
        for method in operations:
            yield method.upper(), shown


def test_locally_with_no_sign_in_you_are_the_dev_user(client):
    me = client.get("/api/me").json()
    assert me["email"] == config.DEV_USER_EMAIL and me["is_admin"] is True


def test_signed_out_visitors_get_nothing(production):
    signed_out = TestClient(app, base_url="https://app.example.org", follow_redirects=False)
    for path in ("/", "/api/me", "/static-file-that-does-not-exist.js"):
        assert signed_out.get(path).status_code in (302, 401), path


def test_someone_who_is_not_an_administrator_is_refused_everywhere(person):
    stranger = person(STRANGER)
    for path in ("/", "/api/me"):
        assert stranger.get(path).status_code == 403, path


def test_an_administrator_gets_an_account_on_first_sign_in(person):
    me = person(ALICE).get("/api/me")
    assert me.status_code == 200 and me.json()["email"] == ALICE and me.json()["is_admin"] is True
    with owned.unscoped(), SessionLocal() as db:
        assert db.query(models.User).filter_by(email=ALICE).count() == 1


def test_different_administrators_are_different_users(person):
    assert person(ALICE).get("/api/me").json()["id"] != person(BOB).get("/api/me").json()["id"]


def test_no_route_is_reachable_without_signing_in(production):
    signed_out = TestClient(app, base_url="https://app.example.org", follow_redirects=False)
    for method, path in every_route():
        if path == "/api/version":
            continue
        concrete = re.sub(r"\{[^}]+\}", "1", path)  # any path parameter becomes 1
        resp = signed_out.request(method, concrete, json={} if method in ("POST", "PATCH", "PUT") else None)
        assert resp.status_code in (302, 401), (method, path, resp.status_code)


def test_two_people_never_see_each_others_bookmarks(person):
    from tests.test_bookmarks import CHROME, FIREFOX

    alice, bob = person(ALICE), person(BOB)
    assert alice.post("/api/import", json={"profile": "Personal", "html": CHROME}).status_code == 200
    assert bob.post("/api/import", json={"profile": "Bobs", "html": FIREFOX}).json()["new_bookmarks"] == 2  # alice's pie is not his
    assert bob.get("/api/bookmarks").json()["total"] == 2
    assert all(p["profile"] == "Bobs" for b in bob.get("/api/bookmarks").json()["items"] for p in b["places"])
    assert bob.get("/api/bookmarks", params={"q": "loose"}).json()["total"] == 0
    assert bob.get("/api/bookmarks", params={"profile": "Personal"}).json()["total"] == 0
    assert [p["name"] for p in bob.get("/api/facets").json()["profiles"]] == ["Bobs"]
    assert alice.get("/api/bookmarks").json()["total"] == 3


def test_two_people_cannot_mark_each_others_bookmarks(person):
    from tests.test_bookmarks import CHROME

    alice, bob = person(ALICE), person(BOB)
    alice.post("/api/import", json={"profile": "Personal", "html": CHROME})
    bob.post("/api/import", json={"profile": "Bobs", "html": CHROME})  # the same addresses, his own copies
    hers = alice.get("/api/bookmarks").json()["items"][0]["id"]
    assert bob.patch(f"/api/bookmarks/{hers}", json={"favorite": True}).status_code == 404
    assert bob.patch(f"/api/bookmarks/{hers}", json={"verdict": "discard"}).status_code == 404
    assert alice.get("/api/facets").json()["verdicts"] == {"undecided": 3, "keep": 0, "discard": 0, "favorite": 0}
    his = bob.get("/api/bookmarks").json()["items"][0]["id"]
    assert bob.patch(f"/api/bookmarks/{his}", json={"favorite": True}).status_code == 200
    assert alice.get("/api/bookmarks", params={"show": "favorite"}).json()["total"] == 0
    assert bob.get("/api/facets").json()["verdicts"]["favorite"] == 1


def test_a_friend_let_in_has_their_own_private_bookmarks(person):
    from tests.test_bookmarks import CHROME, FIREFOX

    alice, friend = person(ALICE), person("friend@example.com")
    alice.post("/api/users", json={"email": "friend@example.com"})
    alice.post("/api/import", json={"profile": "Personal", "html": CHROME})
    assert friend.get("/api/bookmarks").json()["total"] == 0  # starts empty: none of the administrator's
    assert friend.post("/api/import", json={"profile": "Laptop", "html": FIREFOX}).json()["new_bookmarks"] == 2
    hers = alice.get("/api/bookmarks").json()["items"][0]["id"]
    assert friend.patch(f"/api/bookmarks/{hers}", json={"verdict": "discard"}).status_code == 404
    theirs = friend.get("/api/bookmarks").json()["items"][0]["id"]
    assert alice.patch(f"/api/bookmarks/{theirs}", json={"verdict": "discard"}).status_code == 404
    assert [p["name"] for p in alice.get("/api/facets").json()["profiles"]] == ["Personal"]
    assert alice.get("/api/bookmarks").json()["total"] == 3
