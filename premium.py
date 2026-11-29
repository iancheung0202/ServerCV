import logging
import os
import re
import time

import requests
from flask import Blueprint, abort, jsonify, redirect, render_template, request, session

import database
import discord_api
import records
from auth import limiter, login_required, staff_guilds

CURRENCY = "USD"
TIMEOUT = 10
ORDER_ID = re.compile(r"^[A-Z0-9]{8,32}$")
STAFF = ("Server Owner", "Administrator", "Moderator")

premium = Blueprint("premium", __name__)


def gift_servers():
    return [s for s in os.environ.get("PREMIUM_SERVERS", "").split(",") if s]


def get_order(order_id):
    base = os.environ["PAYPAL_API_BASE"]
    token = requests.post(
        f"{base}/v1/oauth2/token",
        auth=(os.environ["PAYPAL_CLIENT_ID"], os.environ["PAYPAL_CLIENT_SECRET"]),
        data={"grant_type": "client_credentials"},
        timeout=TIMEOUT,
    )
    token.raise_for_status()
    order = requests.get(
        f"{base}/v2/checkout/orders/{order_id}",
        headers={"Authorization": f"Bearer {token.json()['access_token']}"},
        timeout=TIMEOUT,
    )
    order.raise_for_status()
    return order.json()


def paid_in_full(order, user_id):
    """True when the order is one captured payment of the Premium price for this user."""
    units = order.get("purchase_units") or []
    if order.get("status") != "COMPLETED" or len(units) != 1:
        return False
    captures = units[0].get("payments", {}).get("captures") or []
    if units[0].get("custom_id") != user_id or len(captures) != 1:
        return False
    amount = captures[0].get("amount", {})
    return (
        captures[0].get("status") == "COMPLETED"
        and amount.get("currency_code") == CURRENCY
        and amount.get("value") == os.environ["PREMIUM_PRICE"]
    )


def grant(user_id, source):
    database.update_user(
        user_id, {"premium": True, "premium_since": int(time.time()), **source}
    )


@premium.route("/premium")
@limiter.limit("20 per minute")
@login_required
def page():
    user_id = session["user_id"]
    return render_template(
        "pages/premium.html",
        me=records.brief(user_id),
        premium=records.is_premium(user_id),
        price=os.environ["PREMIUM_PRICE"],
        currency=CURRENCY,
        paypal_client_id=os.environ["PAYPAL_CLIENT_ID"],
        limits=records,
    )


@premium.route("/payment/activate", methods=["POST"])
@limiter.limit("5 per minute")
@login_required
def activate():
    user_id = session["user_id"]
    order_id = (request.get_json(silent=True) or {}).get("order_id")
    if not isinstance(order_id, str) or not ORDER_ID.match(order_id):
        return jsonify(error="That payment could not be read."), 400
    if database.find("Dashboard Users", "paypal_order_id", order_id):
        return jsonify(error="That payment was already used."), 400
    try:
        order = get_order(order_id)
    except requests.RequestException:
        logging.warning("PayPal lookup failed for order %s", order_id)
        return jsonify(error="PayPal did not answer. You were not charged twice."), 502
    if not paid_in_full(order, user_id):
        logging.warning("PayPal order %s rejected for user %s", order_id, user_id)
        return jsonify(error="That payment could not be confirmed."), 400
    grant(user_id, {"paypal_order_id": order_id})
    return jsonify(success=True)


@premium.route("/premium/<server_id>", methods=["GET", "POST"])
@limiter.limit("10 per minute")
@login_required
def gift(server_id):
    user_id = session["user_id"]
    if server_id not in gift_servers():
        abort(404)
    guild = staff_guilds().get(server_id)
    if not guild or guild["role"] not in STAFF:
        abort(403, ("Staff only", "This offer is for staff of that server."))
    if request.method == "POST":
        if not records.is_premium(user_id):
            grant(user_id, {"premium_source": f"server_redemption_{server_id}"})
        return redirect(f"/premium/{server_id}")
    return render_template(
        "pages/premium_gift.html",
        me=records.brief(user_id),
        premium=records.is_premium(user_id),
        server={
            "name": guild["name"],
            "icon": discord_api.icon_url(server_id, guild.get("icon")),
            "tile": discord_api.tile_colour(server_id),
        },
    )
