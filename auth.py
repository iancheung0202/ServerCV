import hmac
import logging
import os
import secrets
from functools import wraps
from urllib.parse import quote, urlencode

import requests
from flask import Blueprint, abort, redirect, request, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import database
import discord_api

SCOPE = "identify guilds"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

auth = Blueprint("auth", __name__)


def rate_limit_key():
    return session.get("user_id") or get_remote_address()


limiter = Limiter(key_func=rate_limit_key)


def safe_path(path):
    if path and path.startswith("/") and not path.startswith(("//", "/\\")):
        return path
    return "/dashboard"


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def check_csrf():
    if request.method not in UNSAFE_METHODS:
        return
    sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
    if not hmac.compare_digest(sent, session.get("csrf_token", "")) or not sent:
        abort(403, ("Session expired", "Reload the page and try again."))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            if request.method != "GET":
                abort(401)
            return redirect(
                f"/login?redirect_to={quote(request.full_path.rstrip('?'))}"
            )
        return view(*args, **kwargs)

    return wrapped


def staff_guilds():
    try:
        guilds = discord_api.get_user_guilds(session["discord_token"])
    except requests.RequestException:
        session.clear()
        if request.method != "GET":
            abort(401)
        abort(redirect(f"/login?redirect_to={quote(request.full_path.rstrip('?'))}"))
    staff = {}
    for guild_id, guild in guilds.items():
        role = discord_api.guild_role(guild)
        if role != "Member":
            staff[guild_id] = {**guild, "role": role}
    return staff


@auth.route("/login")
@limiter.limit("10 per minute")
def login():
    session["oauth_state"] = secrets.token_urlsafe(32)
    session["redirect_to"] = safe_path(request.args.get("redirect_to"))
    query = urlencode(
        {
            "client_id": os.environ["CLIENT_ID"],
            "redirect_uri": os.environ["REDIRECT_URI"],
            "response_type": "code",
            "scope": SCOPE,
            "state": session["oauth_state"],
            "prompt": "none",
        }
    )
    return redirect(f"{discord_api.API}/oauth2/authorize?{query}")


@auth.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect("/")


def finish_login(code, state):
    expected = session.pop("oauth_state", "")
    if not expected or not hmac.compare_digest(state or "", expected):
        abort(400, ("Login failed", "The login link expired. Start again."))

    try:
        token = discord_api.exchange_code(code)
        user = discord_api.get_current_user(token)
    except requests.RequestException:
        logging.warning("Discord login failed")
        abort(502, ("Login failed", "Discord did not answer. Try again."))

    redirect_to = session.pop("redirect_to", "/dashboard")
    session.clear()
    session.permanent = True
    session["user_id"] = str(user["id"])
    session["username"] = user["username"]
    session["discord_token"] = token
    database.save_user(user)
    return redirect(safe_path(redirect_to))
