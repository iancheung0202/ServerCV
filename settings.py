from flask import Blueprint, abort, redirect, render_template, request, session

import database
import discord_api
import records
from auth import limiter, login_required, staff_guilds

settings = Blueprint("settings", __name__)


@settings.route("/settings", methods=["GET", "POST"])
@limiter.limit("10 per minute")
@login_required
def user_settings():
    user_id = session["user_id"]
    user = database.get_user(user_id) or {}
    premium = records.is_premium(user_id)
    slug, links, error = user.get("vanity_url", ""), user.get("socials") or [], None
    if request.method == "POST":
        slug, links = request.form.get("vanity_url", ""), request.form.getlist(
            "socials"
        )
        try:
            fields = {"socials": records.clean_links(links, user_id)}
            if premium:
                fields["vanity_url"] = records.clean_slug(
                    slug, database.find_user_id, user_id
                )
            database.update_user(user_id, fields)
            return redirect("/settings?saved=1")
        except records.Invalid as e:
            error = str(e)
    page = render_template(
        "pages/settings.html",
        me=records.brief(user_id),
        premium=premium,
        slug=slug,
        links=links,
        link_limit=records.social_limit(user_id),
        error=error,
        saved="saved" in request.args,
    )
    return page, 400 if error else 200


@settings.route("/settings/<server_id>", methods=["GET", "POST"])
@limiter.limit("10 per minute")
@login_required
def server_settings(server_id):
    user_id = session["user_id"]
    guild = staff_guilds().get(server_id)
    if not guild or guild["role"] not in ("Server Owner", "Administrator"):
        abort(403, ("Not your server", "Only its owner and admins can open this."))
    can_edit = guild["role"] == "Server Owner" and records.is_premium(user_id)
    slug, error = database.get_server_slug(server_id), None
    slug = "" if slug == server_id else slug
    if request.method == "POST":
        if not can_edit:
            abort(403)
        slug = request.form.get("vanity_url", "")
        try:
            slug = records.clean_slug(slug, database.find_server_id, server_id)
            database.update_server(server_id, {"vanity_url": slug})
            return redirect(f"/settings/{server_id}?saved=1")
        except records.Invalid as e:
            error = str(e)
    channel_id = database.get_notification_config(server_id).get("notification_channel")
    page = render_template(
        "pages/server_settings.html",
        server={
            "id": server_id,
            "name": guild["name"],
            "icon": discord_api.icon_url(server_id, guild.get("icon")),
            "tile": discord_api.tile_colour(server_id),
        },
        role=guild["role"],
        can_edit=can_edit,
        slug=slug,
        bot_joined=discord_api.get_guild(server_id) is not None,
        invite=discord_api.bot_invite(server_id),
        channel_id=channel_id,
        channel=discord_api.get_channel_name(channel_id) if channel_id else None,
        error=error,
        saved="saved" in request.args,
    )
    return page, 400 if error else 200
