"""Letting other people in (--with-members): an administrator adds and removes people from the dashboard's Users page (these
routes), and anyone not added is refused. Add your own two-person tests for every table in test_access.py: a friend and an
administrator must each be refused the other's rows, and every row a friend makes belongs to them alone."""
from app import config
from tests.conftest import ALICE

FRIEND = "friend@example.com"
STRANGER = "stranger@example.com"


def test_a_friend_an_administrator_lets_in_gets_their_own_account(person):
    alice, friend = person(ALICE), person(FRIEND)
    assert friend.get("/api/me").status_code == 403  # not added yet
    added = alice.post("/api/users", json={"email": "  Friend@Example.com "})
    assert added.status_code == 200 and added.json()["status"] == "active" and added.json()["is_admin"] is False
    me = friend.get("/api/me")
    assert me.status_code == 200 and me.json()["email"] == FRIEND and me.json()["is_admin"] is False
    assert me.json()["id"] != alice.get("/api/me").json()["id"]


def test_a_removed_friend_is_refused_and_can_be_restored(person):
    alice, friend = person(ALICE), person(FRIEND)
    user = alice.post("/api/users", json={"email": FRIEND}).json()
    assert alice.patch(f"/api/users/{user['id']}", json={"status": "removed"}).json()["status"] == "removed"
    for path in ("/", "/api/me"):
        assert friend.get(path).status_code == 403, path
    assert alice.post("/api/users", json={"email": FRIEND}).json()["status"] == "active"
    assert friend.get("/api/me").status_code == 200


def test_only_administrators_manage_who_has_access(person):
    alice, friend, stranger = person(ALICE), person(FRIEND), person(STRANGER)
    alice.post("/api/users", json={"email": FRIEND})
    mine = alice.get("/api/users").json()
    assert {(u["email"], u["is_admin"]) for u in mine if u["email"] != config.DEV_USER_EMAIL} == {(ALICE, True), (FRIEND, False)}
    friend_id = next(u["id"] for u in mine if u["email"] == FRIEND)
    alice_id = next(u["id"] for u in mine if u["email"] == ALICE)
    for who in (friend, stranger):
        assert who.get("/api/users").status_code == 403
        assert who.post("/api/users", json={"email": STRANGER}).status_code == 403
        assert who.patch(f"/api/users/{friend_id}", json={"status": "removed"}).status_code == 403
    assert stranger.get("/api/me").status_code == 403  # asking did not let them in
    assert alice.patch(f"/api/users/{alice_id}", json={"status": "removed"}).status_code == 409  # an administrator's access can't be changed
    assert alice.patch("/api/users/9999", json={"status": "removed"}).status_code == 404
    assert alice.post("/api/users", json={"email": "not-an-email"}).status_code == 400
    assert alice.get("/api/me").status_code == 200


def test_the_stats_are_for_administrators_and_list_every_account(person):
    alice, friend = person(ALICE), person(FRIEND)
    alice.post("/api/users", json={"email": FRIEND})
    assert friend.get("/api/admin/stats").status_code == 403
    body = alice.get("/api/admin/stats")
    assert body.status_code == 200
    accounts = {a["email"]: a for a in body.json()["accounts"]}
    assert {ALICE, FRIEND} <= set(accounts) and accounts[FRIEND]["status"] == "active"
