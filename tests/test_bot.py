import types

import pytest

import bot

EXP_ID = "0f8fad5b-d9cb-469f-a165-70867728950e"


@pytest.fixture
def request_(db):
    db.data = {
        "Dashboard Users": {"3": {"username": "mod"}},
        "Experiences": {
            EXP_ID: {
                "user_id": "3",
                "server_id": "900",
                "server_name": "Cafe",
                "role_title": "Helper",
                "start_month": "1",
                "start_year": "2024",
                "requester_role": "Moderator",
                "status": "pending",
            }
        },
    }
    return db.data["Experiences"]


@pytest.mark.parametrize(
    "role,user,allowed",
    [
        ("Server Owner", "1", True),
        ("Administrator", "2", True),
        ("Administrator", "3", False),
        ("Member", "4", False),
    ],
)
def test_button_follows_the_site_rules(request_, role, user, allowed):
    done, message = bot.answer("approve", EXP_ID, role, user)
    assert done == allowed
    assert (request_[EXP_ID]["status"] == "approved") == allowed
    if allowed:
        assert request_[EXP_ID]["approved_by"] == user and user in message


def test_admin_cannot_approve_another_admin(request_):
    request_[EXP_ID]["requester_role"] = "Administrator"
    done, message = bot.answer("approve", EXP_ID, "Administrator", "2")
    assert not done and "owner" in message


def test_reject_removes_the_request(request_):
    assert bot.answer("reject", EXP_ID, "Server Owner", "1")[0]
    assert EXP_ID not in request_


def test_a_request_is_answered_once(request_):
    assert bot.answer("approve", EXP_ID, "Server Owner", "1")[0]
    assert not bot.answer("reject", EXP_ID, "Server Owner", "1")[0]
    assert request_[EXP_ID]["status"] == "approved"
    assert not bot.answer("approve", "missing", "Server Owner", "1")[0]


def test_button_ids_only_match_real_entry_ids():
    pattern = bot.ReviewButton.__discord_ui_compiled_template__
    assert pattern.fullmatch(f"cv:approve:{EXP_ID}")
    assert not pattern.fullmatch("cv:approve:../Dashboard Users")
    assert not pattern.fullmatch(f"cv:delete:{EXP_ID}")


def test_request_and_record_messages(request_):
    embed = bot.request_embed(EXP_ID, request_[EXP_ID])
    assert embed.title == "Helper at Cafe" and "<@3>" in embed.description
    assert [f.value for f in embed.fields] == ["Jan 2024", "Still active", "Moderator"]

    bot.answer("approve", EXP_ID, "Server Owner", "1")
    user = types.SimpleNamespace(
        display_name="Mod", display_avatar=types.SimpleNamespace(url="https://x/a.png")
    )
    record = bot.record_embed(user, bot.records.approved_for_user("3"))
    assert "**Helper**, Cafe" in record.description
    assert "No confirmed" in bot.record_embed(user, []).description
