from urllib.parse import parse_qs, urlparse

import pytest

import auth
import discord_api

USER = {"id": "111", "username": "ian", "global_name": "Ian", "avatar": "a" * 32}


@pytest.fixture
def discord(monkeypatch):
    monkeypatch.setattr(discord_api, "exchange_code", lambda code: "token")
    monkeypatch.setattr(discord_api, "get_current_user", lambda token: USER)


def start_login(client, redirect_to=""):
    r = client.get(f"/login?redirect_to={redirect_to}")
    return parse_qs(urlparse(r.headers["Location"]).query)["state"][0]


def test_login_sends_state_to_discord(client):
    state = start_login(client)
    with client.session_transaction() as s:
        assert s["oauth_state"] == state and len(state) >= 32


def test_callback_rejects_wrong_or_missing_state(client, discord):
    start_login(client)
    assert client.get("/dashboard?code=abc&state=wrong").status_code == 400
    assert client.get("/dashboard?code=abc").status_code == 400
    with client.session_transaction() as s:
        assert "user_id" not in s


def test_callback_logs_in_and_never_stores_the_token(client, db, discord):
    state = start_login(client, "/settings")
    r = client.get(f"/dashboard?code=abc&state={state}")
    assert r.headers["Location"] == "/settings"
    with client.session_transaction() as s:
        assert s["user_id"] == "111"
    saved = db.data["Dashboard Users"]["111"]
    assert saved["username"] == "ian"
    assert "discord_token" not in saved


@pytest.mark.parametrize(
    "path", ["https://evil.example", "//evil.example", "/\\evil.example", "evil", ""]
)
def test_redirect_after_login_stays_on_site(path):
    assert auth.safe_path(path) == "/dashboard"
    assert auth.safe_path("/u/ian?tab=audit") == "/u/ian?tab=audit"


def test_post_without_csrf_token_is_refused(client):
    with client.session_transaction() as s:
        s["user_id"] = "111"
        s["csrf_token"] = "good"
    assert client.post("/logout").status_code == 403
    assert client.post("/logout", data={"csrf_token": "bad"}).status_code == 403
    assert client.post("/logout", headers={"X-CSRF-Token": "good"}).status_code == 302
    with client.session_transaction() as s:
        assert "user_id" not in s


def test_logout_ignores_get(client):
    with client.session_transaction() as s:
        s["user_id"] = "111"
    assert client.get("/logout").status_code in (404, 405)
    with client.session_transaction() as s:
        assert s["user_id"] == "111"


def test_security_headers_and_cookie_flags(client):
    r = client.get("/login")
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self';" in csp and "paypal" not in csp
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    cookie = r.headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert "paypal" in client.get("/premium").headers["Content-Security-Policy"]
