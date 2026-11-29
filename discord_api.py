import os
import re
import time
from urllib.parse import urlencode

import requests

API = "https://discord.com/api/v10"
CDN = "https://cdn.discordapp.com"
TIMEOUT = 5
USER_GUILDS_TTL = 60
ADMINISTRATOR = 0x8
# kick, ban, manage channels, guild, messages, nicknames, roles, webhooks
MODERATOR = 0x2 | 0x4 | 0x10 | 0x20 | 0x2000 | 0x8000000 | 0x10000000 | 0x20000000

_user_guilds_cache = {}
_HASH = re.compile(r"^(a_)?[0-9a-f]{32}$")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
TILE_COLOURS = ["#5865f2", "#747f8d", "#3ba55c", "#f0b232", "#f23f43", "#eb459e"]

_guild_cache = {}
GUILD_TTL = 300


def _asset(kind, owner_id, asset_hash, size, animated=False):
    if (
        not asset_hash
        or not _HASH.match(str(asset_hash))
        or not str(owner_id).isdigit()
    ):
        return None
    ext = "gif" if animated and asset_hash.startswith("a_") else "png"
    return f"{CDN}/{kind}/{owner_id}/{asset_hash}.{ext}?size={size}"


def avatar_url(user_id, avatar_hash, size=128):
    return _asset("avatars", user_id, avatar_hash, size)


def icon_url(server_id, icon_hash, size=128):
    return _asset("icons", server_id, icon_hash, size)


def banner_url(owner_id, banner_hash, size=1024):
    return _asset("banners", owner_id, banner_hash, size, animated=True)


def tile_colour(snowflake):
    try:
        return TILE_COLOURS[(int(snowflake) >> 22) % len(TILE_COLOURS)]
    except (TypeError, ValueError):
        return TILE_COLOURS[0]


def safe_hex(colour, default="#232428"):
    return colour if colour and _HEX.match(colour) else default


def snowflake_time(snowflake):
    return ((int(snowflake) >> 22) + 1420070400000) / 1000


def get_guild(server_id):
    if not str(server_id).isdigit():
        return None
    hit = _guild_cache.get(server_id)
    if hit and time.time() - hit[0] < GUILD_TTL:
        return hit[1]
    guild = None
    try:
        r = requests.get(
            f"{API}/guilds/{server_id}",
            params={"with_counts": "true"},
            headers={"Authorization": f"Bot {os.environ['BOT_TOKEN']}"},
            timeout=TIMEOUT,
        )
        if r.status_code == 200:
            guild = r.json()
    except Exception:
        guild = None
    _guild_cache[server_id] = (time.time(), guild)
    return guild


def bot_invite(server_id):
    query = urlencode(
        {
            "client_id": os.environ["CLIENT_ID"],
            "permissions": 2048,
            "scope": "bot applications.commands",
            "guild_id": server_id,
        }
    )
    return f"https://discord.com/oauth2/authorize?{query}"


def get_channel_name(channel_id):
    try:
        r = requests.get(
            f"{API}/channels/{channel_id}",
            headers={"Authorization": f"Bot {os.environ['BOT_TOKEN']}"},
            timeout=TIMEOUT,
        )
        return r.json().get("name") if r.status_code == 200 else None
    except requests.RequestException:
        return None


def exchange_code(code):
    r = requests.post(
        f"{API}/oauth2/token",
        data={
            "client_id": os.environ["CLIENT_ID"],
            "client_secret": os.environ["CLIENT_SECRET"],
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": os.environ["REDIRECT_URI"],
        },
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def get_current_user(token):
    r = requests.get(
        f"{API}/users/@me",
        headers={"Authorization": f"Bearer {token}"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def get_user_guilds(token):
    cached = _user_guilds_cache.get(token)
    if cached and cached[0] > time.time():
        return cached[1]
    r = requests.get(
        f"{API}/users/@me/guilds",
        headers={"Authorization": f"Bearer {token}"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    guilds = {g["id"]: g for g in r.json()}
    _user_guilds_cache[token] = (time.time() + USER_GUILDS_TTL, guilds)
    return guilds


def guild_role(guild):
    permissions = int(guild.get("permissions", 0))
    if guild.get("owner"):
        return "Server Owner"
    if permissions & ADMINISTRATOR:
        return "Administrator"
    if permissions & MODERATOR:
        return "Moderator"
    return "Member"
