import pytest

import discord_api

OWNER, ADMIN, MOD = "1", "2", "3"
GUILD = {"id": "900", "name": "Cafe", "icon": None}
ROLES = {
    OWNER: {**GUILD, "owner": True, "permissions": "0"},
    ADMIN: {**GUILD, "permissions": "8"},
    MOD: {**GUILD, "permissions": "2"},
}


@pytest.fixture
def as_user(client, db, monkeypatch):
    db.data = {
        "Dashboard Users": {
            OWNER: {"username": "owner", "premium": True},
            ADMIN: {"username": "admin", "premium": True, "vanity_url": "taken"},
            MOD: {"username": "mod"},
        },
        "Dashboard Servers": {"555": {"vanity_url": "other"}},
    }
    monkeypatch.setattr(
        discord_api, "get_user_guilds", lambda token: {"900": ROLES[token]}
    )
    monkeypatch.setattr(discord_api, "get_guild", lambda server_id: None)

    def login(user_id):
        with client.session_transaction() as s:
            s.update(user_id=user_id, discord_token=user_id, csrf_token="t")
        return client

    return login


def post(client, path, data):
    return client.post(path, data=data, headers={"X-CSRF-Token": "t"})


def test_settings_needs_login(client):
    assert "/login" in client.get("/settings").headers["Location"]


@pytest.mark.parametrize(
    "link", ["javascript:alert(1)", "http://example.com", "data:text/html,x", "x"]
)
def test_profile_links_must_be_https(as_user, db, link):
    r = post(as_user(MOD), "/settings", {"socials": [link]})
    assert r.status_code == 400
    assert "socials" not in db.data["Dashboard Users"][MOD]


def test_free_accounts_get_three_links_and_no_custom_link(as_user, db):
    client = as_user(MOD)
    links = [f"https://example.com/{n}" for n in range(4)]
    assert post(client, "/settings", {"socials": links}).status_code == 400
    r = post(client, "/settings", {"socials": links[:3], "vanity_url": "modname"})
    assert r.status_code == 302
    saved = db.data["Dashboard Users"][MOD]
    assert saved["socials"] == links[:3] and "vanity_url" not in saved


@pytest.mark.parametrize("slug", ["taken", "has space", "a/b", "12345", "x" * 33])
def test_bad_or_taken_profile_links_are_refused(as_user, db, slug):
    assert post(as_user(OWNER), "/settings", {"vanity_url": slug}).status_code == 400
    assert "vanity_url" not in db.data["Dashboard Users"][OWNER]


def test_premium_account_sets_and_clears_its_link(as_user, db):
    client = as_user(OWNER)
    assert post(client, "/settings", {"vanity_url": "the_owner"}).status_code == 302
    assert db.data["Dashboard Users"][OWNER]["vanity_url"] == "the_owner"
    assert post(client, "/settings", {"vanity_url": ""}).status_code == 302
    assert db.data["Dashboard Users"][OWNER]["vanity_url"] == ""


def test_only_a_premium_owner_changes_the_server_link(as_user, db):
    assert post(as_user(MOD), "/settings/900", {"vanity_url": "x1"}).status_code == 403
    assert (
        post(as_user(ADMIN), "/settings/900", {"vanity_url": "x1"}).status_code == 403
    )
    client = as_user(OWNER)
    assert post(client, "/settings/900", {"vanity_url": "other"}).status_code == 400
    assert post(client, "/settings/900", {"vanity_url": "cafe"}).status_code == 302
    assert db.data["Dashboard Servers"]["900"]["vanity_url"] == "cafe"


def test_server_settings_explains_the_bot_state(as_user, db, monkeypatch):
    client = as_user(ADMIN)
    assert b"Add the bot" in client.get("/settings/900").data
    monkeypatch.setattr(discord_api, "get_guild", lambda server_id: GUILD)
    assert b"no channel is chosen" in client.get("/settings/900").data
    db.data["Request Notification Config"] = {"900": {"notification_channel": 7}}
    monkeypatch.setattr(discord_api, "get_channel_name", lambda channel_id: "staff")
    assert b"#staff" in client.get("/settings/900").data
