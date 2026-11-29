import discord_api
import records

EVIL = '<script>alert(1)</script>"><img src=x onerror=alert(1)>'


def seed(db, **exp):
    db.data = {
        "Dashboard Users": {
            "111": {
                "username": "ian",
                "global_name": EVIL,
                "avatar": "a" * 32,
                "banner_color": "red;x:y",
                "premium": True,
                "vanity_url": "ian",
                "socials": [
                    "https://github.com/x",
                    "javascript:alert(1)",
                    "http://plain.example",
                    "https://x.com/" + "a" * 300,
                ],
            },
            "222": {"username": "admin"},
        },
        "Dashboard Servers": {"900": {"vanity_url": "cafe"}},
        "Experiences": {
            "e1": {
                "user_id": "111",
                "server_id": "900",
                "server_name": EVIL,
                "role_title": EVIL,
                "description": EVIL,
                "start_month": "04",
                "start_year": "2021",
                "end_month": "",
                "end_year": "",
                "status": "approved",
                "requester_role": "Server Owner",
                "approved_by": "222",
                "requested_at": 1700000000,
                "server_icon": "../../evil",
                **exp,
            },
            "e2": {
                "user_id": "111",
                "server_id": "900",
                "server_name": "Cafe",
                "role_title": "Mod",
                "start_month": "1",
                "start_year": "2022",
                "end_month": "3",
                "end_year": "2022",
                "status": "approved",
                "requester_role": "Moderator",
                "approved_by": "222",
                "requested_at": 1700000001,
                "history": {
                    "h1": {
                        "action": "Edited Approved",
                        "user_id": "111",
                        "timestamp": 1700000500,
                        "details": {"role_title": EVIL},
                    }
                },
            },
            "e3": {
                "user_id": "111",
                "server_id": "900",
                "server_name": "Cafe",
                "role_title": "Secret pending",
                "start_month": "1",
                "start_year": "2023",
                "status": "pending",
                "requester_role": "Moderator",
            },
        },
    }


def test_formatting():
    assert records.fmt_tenure(67) == "5y 7m"
    assert records.fmt_tenure(12) == "1y"
    assert records.fmt_tenure(0) == "1m"
    assert records.fmt_month(records.month_index("04", "2021")) == "Apr 2021"
    assert records.month_index("13", "2021") is None
    assert records.month_index("", None) is None


def test_cdn_urls_reject_bad_hashes():
    assert discord_api.avatar_url("1", "a" * 32).endswith(".png?size=128")
    assert discord_api.banner_url("1", "a_" + "b" * 32).endswith(".gif?size=1024")
    assert discord_api.icon_url("1", "../../x") is None
    assert discord_api.icon_url("1", None) is None
    assert discord_api.safe_hex("red;x:y") == "#232428"


def test_links_https_only():
    links = records.safe_links(
        [
            "https://www.github.com/x",
            "javascript:alert(1)",
            "http://a.example",
            "data:text/html,x",
            5,
        ]
    )
    assert links == [{"url": "https://www.github.com/x", "label": "GitHub"}]


def test_profile_escapes_and_hides_pending(client, db):
    seed(db)
    for path in ("/u/111", "/u/ian", "/u/ian?tab=audit"):
        r = client.get(path)
        body = r.get_data(as_text=True)
        assert r.status_code == 200
        assert "<script>alert" not in body and "<img src=x" not in body
        assert "javascript:" not in body and "plain.example" not in body
        assert "Secret pending" not in body
        assert "red;x:y" not in body
        assert "evil" not in body
    assert "og:title" in client.get("/u/ian").get_data(as_text=True)


def test_server_tabs(client, db):
    seed(db)
    staff = client.get("/s/cafe").get_data(as_text=True)
    former = client.get("/s/900?tab=former").get_data(as_text=True)
    assert "Owner, 1" in staff and "Former staff, 1" in former
    assert "<script>alert" not in staff + former + client.get(
        "/s/900?tab=audit"
    ).get_data(as_text=True)
    assert "Secret pending" not in staff + former


def test_history_and_missing(client, db):
    seed(db)
    r = client.get("/experience/e2")
    assert r.status_code == 200 and "<script>alert" not in r.get_data(as_text=True)
    for path in (
        "/experience/nope",
        "/u/999",
        "/u/nobody",
        "/s/123",
        "/s/nobody",
        "/definitely-not-here",
    ):
        r = client.get(path)
        assert r.status_code == 404, path
        assert "Continue to ServerCV" in r.get_data(as_text=True)


def test_server_icon_refresh(client, db):
    seed(db)
    discord_api.get_guild = lambda sid: {
        "name": "Cafe",
        "icon": "c" * 32,
        "approximate_member_count": 4276,
    }
    body = client.get("/s/900").get_data(as_text=True)
    assert "4,276 members" in body
    assert db.data["Experiences"]["e1"]["server_icon"] == "c" * 32


def test_landing_shows_a_made_up_record_with_current_dates(client, db):
    page = client.get("/").data.decode()
    assert "Example, not a real person" in page and "John" in page
    assert "Log in with Discord" in page and "cdn.discordapp.com" not in page


def test_static_pages_render(client, db, monkeypatch):
    monkeypatch.setattr("discord_api.get_guild", lambda server_id: None)
    assert b"MystiCraft" in client.get("/partners").data
    assert b"Terms of Service" in client.get("/terms").data
    assert b"Privacy Policy" in client.get("/privacy").data
