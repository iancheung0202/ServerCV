from datetime import datetime, timezone

from flask import Blueprint, abort, render_template, request

import database
import discord_api
import records
from auth import limiter

public = Blueprint("public", __name__)


def _fail(code, title, message):
    abort(code, description=(title, message))


@public.route("/u/<slug>")
@limiter.limit("20 per minute")
def profile(slug):
    user_id = database.find_user_id(slug)
    user = database.get_user(user_id)
    if not user:
        _fail(404, "Record not found", "Nobody has a record at this link.")
    exps = records.approved_for_user(user_id)
    person = records.brief(user_id)
    tab = "audit" if request.args.get("tab") == "audit" else "roles"
    for e in exps:
        e["approver"] = (
            records.brief(e["approved_by"]) if e.get("approved_by") else None
        )
    return render_template(
        "pages/profile.html",
        person=person,
        premium=bool(user.get("premium")),
        banner=discord_api.banner_url(user_id, user.get("banner")),
        banner_colour=discord_api.safe_hex(user.get("banner_color")),
        links=records.safe_links(user.get("socials")),
        current=[e for e in exps if e["active"]],
        past=[e for e in exps if not e["active"]],
        timeline=records.timeline(exps),
        summary=records.summary(exps),
        audit=records.audit(exps) if tab == "audit" else None,
        tab=tab,
        base=f"/u/{person['slug']}",
    )


def _server_identity(server_id, exps_all):
    guild = discord_api.get_guild(server_id)
    if guild:
        for exp_id, exp in exps_all.items():
            fresh = {
                k: v
                for k, v in (
                    ("server_icon", guild.get("icon")),
                    ("server_banner", guild.get("banner")),
                )
                if v and exp.get(k) != v
            }
            if fresh:
                database.update_experience(exp_id, fresh)
        return {
            "name": guild.get("name") or "Unknown server",
            "icon": discord_api.icon_url(server_id, guild.get("icon"), 256),
            "banner": discord_api.banner_url(server_id, guild.get("banner")),
            "about": guild.get("description"),
            "members": guild.get("approximate_member_count"),
        }
    if not exps_all:
        return None
    latest = max(exps_all.values(), key=lambda e: e.get("requested_at") or 0)
    return {
        "name": latest.get("server_name") or "Unknown server",
        "icon": discord_api.icon_url(server_id, latest.get("server_icon"), 256),
        "banner": discord_api.banner_url(server_id, latest.get("server_banner")),
        "about": None,
        "members": None,
    }


@public.route("/s/<slug>")
@limiter.limit("20 per minute")
def server(slug):
    server_id = database.find_server_id(slug)
    if not server_id:
        _fail(404, "Server not found", "No server has a page at this link.")
    exps_all = database.get_server_experiences(server_id)
    identity = _server_identity(server_id, exps_all)
    if not identity:
        _fail(404, "Server not found", "This server has no verified staff yet.")
    exps = records.approved_for_server(server_id)
    for e in exps:
        e["person"] = records.brief(e.get("user_id"))
    current = [e for e in exps if e["active"]]
    former = sorted(
        (e for e in exps if not e["active"]), key=lambda e: e["end_i"], reverse=True
    )
    groups = []
    for e in current:
        if not groups or groups[-1]["label"] != e["rank_label"]:
            groups.append({"label": e["rank_label"], "rows": []})
        groups[-1]["rows"].append(e)
    tab = request.args.get("tab")
    tab = tab if tab in ("former", "audit") else "staff"
    created = datetime.fromtimestamp(
        discord_api.snowflake_time(server_id), timezone.utc
    )
    vanity = database.get_server_slug(server_id)
    return render_template(
        "pages/server.html",
        server=identity,
        server_id=server_id,
        tile=discord_api.tile_colour(server_id),
        created=f"{records.MONTHS[created.month - 1]} {created.day}, {created.year}",
        groups=groups,
        current=current,
        former=former,
        summary=records.summary(exps),
        audit=records.audit(exps) if tab == "audit" else None,
        tab=tab,
        base=f"/s/{vanity}",
    )


@public.route("/experience/<exp_id>")
@limiter.limit("20 per minute")
def experience_history(exp_id):
    exp = records.get(exp_id) if exp_id.replace("-", "").isalnum() else None
    if not exp:
        _fail(404, "Record not found", "This role was removed, or the link is wrong.")
    return render_template(
        "pages/history.html",
        exp=exp,
        owner=records.brief(exp.get("user_id")),
        server_slug=database.get_server_slug(exp.get("server_id")),
        audit=records.audit([exp]),
    )


# Servers that ask applicants for a ServerCV link. Names and icons come from Discord.
PARTNERS = [
    {
        "id": "1136662635039952988",
        "name": "MystiCraft",
        "about": "A Minecraft server running Lifesteal and Vanilla game modes.",
        "invite": "https://discord.gg/mysticraft",
    },
    {
        "id": "791534106919305226",
        "name": "Brawl Café",
        "about": "A Brawl Stars and Clash Royale community with its own clubs and clans.",
        "invite": "https://discord.gg/4gkW32U5EZ",
    },
]


@public.route("/partners")
@limiter.limit("30 per minute")
def partners():
    cards = []
    for partner in PARTNERS:
        guild = discord_api.get_guild(partner["id"]) or {}
        staff = records.approved_for_server(partner["id"])
        cards.append(
            {
                **partner,
                "name": guild.get("name") or partner["name"],
                "icon": discord_api.icon_url(partner["id"], guild.get("icon"), 256),
                "tile": discord_api.tile_colour(partner["id"]),
                "slug": database.get_server_slug(partner["id"]),
                "members": guild.get("approximate_member_count"),
                "staff": sum(1 for e in staff if e["active"]),
            }
        )
    return render_template("pages/partners.html", partners=cards)
