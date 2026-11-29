import pytest

import discord_api

OWNER, ADMIN, MOD, STRANGER = "1", "2", "3", "4"
GUILD = {"id": "900", "name": "Cafe", "icon": None}
ROLES = {
    OWNER: {**GUILD, "owner": True, "permissions": "0"},
    ADMIN: {**GUILD, "permissions": "8"},
    MOD: {**GUILD, "permissions": "2"},
    STRANGER: {**GUILD, "permissions": "0"},
}
ENTRY = {
    "role_title": "Helper",
    "start_month": "3",
    "start_year": "2024",
    "end_month": "",
    "end_year": "",
    "description": "I help.",
}


def exp(user_id, role, status="pending"):
    return {
        "user_id": user_id,
        "server_id": "900",
        "server_name": "Cafe",
        "role_title": "Helper",
        "start_month": "1",
        "start_year": "2024",
        "requester_role": role,
        "status": status,
    }


@pytest.fixture
def as_user(client, db, monkeypatch):
    db.data = {
        "Dashboard Users": {u: {"username": f"user{u}"} for u in ROLES},
        "Experiences": {
            "mod": exp(MOD, "Moderator"),
            "admin": exp(ADMIN, "Administrator"),
            "done": exp(MOD, "Moderator", "approved"),
        },
    }
    monkeypatch.setattr(
        discord_api, "get_user_guilds", lambda token: {"900": ROLES[token]}
    )

    def login(user_id):
        with client.session_transaction() as s:
            s.update(user_id=user_id, discord_token=user_id, csrf_token="t")
        return client

    return login


def post(client, path, data=None):
    return client.post(path, data=data or {}, headers={"X-CSRF-Token": "t"})


def test_logged_out_visitors_are_sent_to_login(client):
    assert "/login" in client.get("/dashboard").headers["Location"]
    assert client.post("/approve/mod", headers={"X-CSRF-Token": ""}).status_code == 403


@pytest.mark.parametrize(
    "user,entry,allowed",
    [
        (OWNER, "mod", True),
        (OWNER, "admin", True),
        (ADMIN, "mod", True),
        (ADMIN, "admin", False),
        (MOD, "mod", False),
        (STRANGER, "mod", False),
    ],
)
def test_who_may_approve(as_user, db, user, entry, allowed):
    r = post(as_user(user), f"/approve/{entry}")
    assert r.status_code == (302 if allowed else 403)
    saved = db.data["Experiences"][entry]
    assert (saved["status"] == "approved") == allowed
    if allowed:
        assert saved["approved_by"] == user


def test_reject_deletes_only_pending_requests(as_user, db):
    client = as_user(OWNER)
    assert post(client, "/reject/done").status_code == 404
    assert post(client, "/reject/mod").status_code == 302
    assert "mod" not in db.data["Experiences"] and "done" in db.data["Experiences"]


def test_requester_cannot_rewrite_an_approved_entry(as_user, db):
    r = post(as_user(MOD), "/edit_pending/done", {**ENTRY, "role_title": "Owner"})
    assert r.status_code == 404
    assert db.data["Experiences"]["done"]["role_title"] == "Helper"


def test_requester_edits_own_pending_request(as_user, db):
    r = post(as_user(MOD), "/edit_pending/mod", {**ENTRY, "role_title": "Senior"})
    assert r.status_code == 302
    saved = db.data["Experiences"]["mod"]
    assert saved["role_title"] == "Senior" and saved["status"] == "pending"
    assert [h["action"] for h in saved["history"].values()] == ["Edited Pending"]


def test_request_takes_server_name_from_discord_not_the_url(as_user, db):
    r = post(as_user(MOD), "/request/900?name=Fake", ENTRY)
    assert r.status_code == 302
    new = [e for e in db.data["Experiences"].values() if e["role_title"] == "Helper"]
    created = next(e for e in new if "requested_at" in e)
    assert created["server_name"] == "Cafe"
    assert created["requester_role"] == "Moderator"
    assert created["status"] == "pending"


def test_members_without_a_staff_role_cannot_request(as_user):
    assert post(as_user(STRANGER), "/request/900", ENTRY).status_code == 403


@pytest.mark.parametrize(
    "change",
    [
        {"role_title": ""},
        {"role_title": "x" * 61},
        {"start_month": "13"},
        {"start_year": "1999"},
        {"start_year": "2999"},
        {"end_month": "1", "end_year": "2023"},
        {"description": "x" * 201},
    ],
)
def test_request_rejects_bad_input(as_user, db, change):
    before = len(db.data["Experiences"])
    r = post(as_user(MOD), "/request/900", {**ENTRY, **change})
    assert r.status_code == 400
    assert len(db.data["Experiences"]) == before


def test_free_accounts_stop_at_five_entries(as_user, db):
    for n in range(3):
        db.data["Experiences"][f"x{n}"] = exp(MOD, "Moderator")
    assert post(as_user(MOD), "/request/900", ENTRY).headers["Location"] == "/premium"


def test_only_the_owner_of_an_entry_sets_its_end_date(as_user, db):
    end = {"end_month": "6", "end_year": "2024"}
    assert post(as_user(OWNER), "/end/done", end).status_code == 403
    assert (
        post(
            as_user(MOD), "/end/done", {"end_month": "6", "end_year": "2023"}
        ).status_code
        == 400
    )
    assert post(as_user(MOD), "/end/done", end).status_code == 302
    assert db.data["Experiences"]["done"]["end_year"] == "2024"


def test_delete_rules(as_user, db):
    assert post(as_user(ADMIN), "/delete/done").status_code == 403
    assert post(as_user(ADMIN), "/delete_pending/mod").status_code == 403
    assert post(as_user(MOD), "/delete_pending/mod").status_code == 302
    assert post(as_user(OWNER), "/delete/done").status_code == 302
    assert set(db.data["Experiences"]) == {"admin"}


def test_pinning_needs_premium(as_user, db):
    assert post(as_user(MOD), "/pin/done").status_code == 403
    db.data["Dashboard Users"][MOD]["premium"] = True
    assert post(as_user(MOD), "/pin/done").status_code == 302
    assert db.data["Experiences"]["done"]["is_pinned"] is True


def test_pages_render_for_each_role(as_user):
    assert b"my-roles" in as_user(MOD).get("/dashboard").data
    page = as_user(OWNER).get("/view/900").data
    assert b"Approve" in page and b"user3" in page
    assert b"Approve" not in as_user(MOD).get("/view/900").data
    assert as_user(MOD).get("/request/900").status_code == 200
    assert as_user(OWNER).get("/edit_accepted/done").status_code == 200
