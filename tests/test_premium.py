import copy

import pytest
import requests

import discord_api
import premium

USER = "42"
ORDER_ID = "8MK386454G3756934"
ORDER = {
    "status": "COMPLETED",
    "purchase_units": [
        {
            "custom_id": USER,
            "payments": {
                "captures": [
                    {
                        "status": "COMPLETED",
                        "amount": {"currency_code": "USD", "value": "9.99"},
                    }
                ]
            },
        }
    ],
}


@pytest.fixture
def paid(client, db, monkeypatch):
    db.data = {"Dashboard Users": {USER: {"username": "buyer"}}}
    order = copy.deepcopy(ORDER)
    monkeypatch.setattr(premium, "get_order", lambda order_id: order)
    with client.session_transaction() as s:
        s.update(user_id=USER, discord_token=USER, csrf_token="t")
    return order


def activate(client, order_id=ORDER_ID):
    return client.post(
        "/payment/activate", json={"order_id": order_id}, headers={"X-CSRF-Token": "t"}
    )


def has_premium(db, user_id=USER):
    return db.data["Dashboard Users"][user_id].get("premium") is True


def test_a_captured_payment_turns_premium_on(client, db, paid):
    assert activate(client).status_code == 200
    assert has_premium(db)
    assert db.data["Dashboard Users"][USER]["paypal_order_id"] == ORDER_ID


def unit(order):
    return order["purchase_units"][0]


def capture(order):
    return unit(order)["payments"]["captures"][0]


@pytest.mark.parametrize(
    "tamper",
    [
        lambda o: o.update(status="APPROVED"),
        lambda o: unit(o).update(custom_id="43"),
        lambda o: unit(o).pop("custom_id"),
        lambda o: capture(o).update(status="PENDING"),
        lambda o: capture(o)["amount"].update(value="0.01"),
        lambda o: capture(o)["amount"].update(currency_code="JPY"),
        lambda o: unit(o)["payments"].update(captures=[]),
        lambda o: o["purchase_units"].append(unit(o)),
    ],
)
def test_orders_that_are_not_this_users_full_payment_are_refused(
    client, db, paid, tamper
):
    tamper(paid)
    assert activate(client).status_code == 400
    assert not has_premium(db)


def test_an_order_is_only_accepted_once(client, db, paid):
    db.data["Dashboard Users"]["43"] = {"paypal_order_id": ORDER_ID}
    assert activate(client).status_code == 400
    assert not has_premium(db)


@pytest.mark.parametrize("order_id", ["", "../v1/x", "abc", None, 5])
def test_malformed_order_ids_never_reach_paypal(
    client, db, paid, monkeypatch, order_id
):
    monkeypatch.setattr(premium, "get_order", lambda order_id: pytest.fail("called"))
    assert activate(client, order_id).status_code == 400


def test_paypal_being_down_does_not_grant_premium(client, db, paid, monkeypatch):
    def down(order_id):
        raise requests.ConnectionError

    monkeypatch.setattr(premium, "get_order", down)
    assert activate(client).status_code == 502
    assert not has_premium(db)


def test_activation_needs_login_and_csrf(client, db, paid):
    r = client.post("/payment/activate", json={"order_id": ORDER_ID})
    assert r.status_code == 403
    client.post("/logout", headers={"X-CSRF-Token": "t"})
    assert activate(client).status_code in (401, 403)
    assert not has_premium(db)


def test_premium_page_allows_paypal_only_there(client, db, paid):
    page = client.get("/premium")
    assert b"paypal-client" in page.data and b"$9.99" in page.data
    assert "paypal.com" in page.headers["Content-Security-Policy"]
    assert (
        "paypal.com" not in client.get("/settings").headers["Content-Security-Policy"]
    )


@pytest.mark.parametrize(
    "permissions,server,status",
    [("2", "900", 302), ("0", "900", 403), ("8", "901", 404)],
)
def test_partner_gift_is_for_staff_of_listed_servers(
    client, db, paid, monkeypatch, permissions, server, status
):
    guild = {"id": server, "name": "Cafe", "permissions": permissions}
    monkeypatch.setattr(discord_api, "get_user_guilds", lambda token: {server: guild})
    r = client.post(f"/premium/{server}", headers={"X-CSRF-Token": "t"})
    assert r.status_code == status
    assert has_premium(db) == (status == 302)
