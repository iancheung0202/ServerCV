from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote

import requests
from flask import Blueprint, abort, redirect, render_template, request, session

import database
import discord_api
import records
from auth import finish_login, limiter, login_required, staff_guilds

REVIEWERS = ("Server Owner", "Administrator")

dashboard = Blueprint("dashboard", __name__)


def count_pending(server_id):
    found = database.get_server_experiences(server_id)
    return sum(1 for exp in found.values() if exp.get("status") == "pending")


def rail(guilds):
    reviewed = [g["id"] for g in guilds.values() if g["role"] in REVIEWERS]
    with ThreadPoolExecutor(max_workers=8) as pool:
        pending = dict(zip(reviewed, pool.map(count_pending, reviewed)))
    servers = [
        {
            "id": g["id"],
            "name": g["name"],
            "role": g["role"],
            "icon": discord_api.icon_url(g["id"], g.get("icon")),
            "tile": discord_api.tile_colour(g["id"]),
            "pending": pending.get(g["id"], 0),
        }
        for g in guilds.values()
    ]
    return sorted(servers, key=lambda s: (-s["pending"], s["name"].lower()))


def load_entry(exp_id, status=None):
    exp = database.get_experience(exp_id)
    if not exp or (status and exp.get("status") != status):
        abort(404)
    role = staff_guilds().get(str(exp["server_id"]), {}).get("role")
    return exp, role


def entry_form(title, exp, owner_id, back, error=None, end_only=False):
    this_year = datetime.now(timezone.utc).year
    page = render_template(
        "pages/entry_form.html",
        title=title,
        exp=exp,
        back=back,
        error=error,
        end_only=end_only,
        months=list(enumerate(records.MONTHS, 1)),
        years=range(this_year, records.FIRST_YEAR - 1, -1),
        title_limit=records.ROLE_TITLE_LIMIT,
        description_limit=records.description_limit(owner_id),
    )
    return page, 400 if error else 200


@dashboard.route("/dashboard")
@limiter.limit("30 per minute")
def home():
    if "code" in request.args:
        return finish_login(request.args["code"], request.args.get("state"))
    return my_record()


@login_required
def my_record():
    user_id = session["user_id"]
    tab = "requests" if request.args.get("tab") == "requests" else "roles"
    pending = records.pending_for_user(user_id)
    return render_template(
        "pages/dashboard.html",
        tab=tab,
        servers=rail(staff_guilds()),
        me=records.brief(user_id),
        premium=records.is_premium(user_id),
        roles=records.approved_for_user(user_id),
        pending=pending,
    )


@dashboard.route("/view/<server_id>")
@limiter.limit("30 per minute")
@login_required
def view(server_id):
    guilds = staff_guilds()
    guild = guilds.get(server_id)
    if not guild:
        abort(403, ("Not your server", "Only staff of a server can open this."))
    user_id = session["user_id"]
    reviewer = guild["role"] in REVIEWERS
    pending, approved = records.for_server(server_id) if reviewer else ([], [])
    for e in pending + approved:
        e["can_review"] = records.can_review(guild["role"], user_id, e)
        e["can_delete"] = records.can_delete(guild["role"], user_id, e)
    servers = rail(guilds)
    return render_template(
        "pages/server_admin.html",
        tab="staff" if request.args.get("tab") == "staff" else "requests",
        servers=servers,
        server=next(s for s in servers if s["id"] == server_id),
        slug=database.get_server_slug(server_id),
        me=records.brief(user_id),
        reviewer=reviewer,
        pending=pending,
        approved=approved,
    )


@dashboard.route("/request/<server_id>", methods=["GET", "POST"])
@limiter.limit("10 per minute")
@login_required
def request_endorsement(server_id):
    user_id = session["user_id"]
    guild = staff_guilds().get(server_id)
    if not guild:
        abort(403, ("Not staff there", "You need a staff role in that server."))
    if records.at_free_limit(user_id):
        return redirect("/premium")
    title = f"Request an endorsement from {guild['name']}"
    back = f"/view/{server_id}"
    if request.method == "GET":
        return entry_form(title, {}, user_id, back)
    try:
        fields = records.clean_entry(request.form, user_id)
    except records.Invalid as e:
        return entry_form(title, request.form, user_id, back, str(e))
    records.create(user_id, guild, guild["role"], fields)
    return redirect("/dashboard?tab=requests")


@dashboard.route("/approve/<exp_id>", methods=["POST"])
@limiter.limit("1 per second")
@login_required
def approve(exp_id):
    exp, role = load_entry(exp_id, "pending")
    if not records.can_review(role, session["user_id"], exp):
        abort(403)
    records.approve(exp_id, session["user_id"])
    return redirect(f"/view/{exp['server_id']}")


@dashboard.route("/reject/<exp_id>", methods=["POST"])
@limiter.limit("1 per second")
@login_required
def reject(exp_id):
    exp, role = load_entry(exp_id, "pending")
    if not records.can_review(role, session["user_id"], exp):
        abort(403)
    database.delete_experience(exp_id)
    return redirect(f"/view/{exp['server_id']}")


def edit(exp_id, status):
    user_id = session["user_id"]
    exp, role = load_entry(exp_id, status)
    own_pending = status == "pending" and str(exp["user_id"]) == user_id
    if not own_pending and not records.can_review(role, user_id, exp):
        abort(403)
    back = "/dashboard?tab=requests" if own_pending else f"/view/{exp['server_id']}"
    if status == "approved":
        back += "?tab=staff"
    title = f"Edit {exp.get('role_title', 'entry')} at {exp.get('server_name', '')}"
    owner_id = str(exp["user_id"])
    if request.method == "GET":
        return entry_form(title, exp, owner_id, back)
    try:
        fields = records.clean_entry(request.form, owner_id)
    except records.Invalid as e:
        return entry_form(title, request.form, owner_id, back, str(e))
    records.edit(exp_id, exp, user_id, fields)
    return redirect(back)


@dashboard.route("/edit_pending/<exp_id>", methods=["GET", "POST"])
@limiter.limit("10 per minute")
@login_required
def edit_pending(exp_id):
    return edit(exp_id, "pending")


@dashboard.route("/edit_accepted/<exp_id>", methods=["GET", "POST"])
@limiter.limit("10 per minute")
@login_required
def edit_accepted(exp_id):
    return edit(exp_id, "approved")


@dashboard.route("/end/<exp_id>", methods=["GET", "POST"])
@limiter.limit("10 per minute")
@login_required
def end(exp_id):
    user_id = session["user_id"]
    exp = database.get_experience(exp_id)
    if not exp or exp.get("status") != "approved":
        abort(404)
    if str(exp["user_id"]) != user_id:
        abort(403)
    title = f"When did {exp.get('role_title', 'this role')} end?"
    if request.method == "GET":
        return entry_form(title, exp, user_id, "/dashboard", end_only=True)
    try:
        start = records.month_index(exp.get("start_month"), exp.get("start_year"))
        fields = records.clean_end(request.form, start or 0)
    except records.Invalid as e:
        form = {**exp, **request.form}
        return entry_form(title, form, user_id, "/dashboard", str(e), end_only=True)
    records.end(exp_id, user_id, fields)
    return redirect("/dashboard")


@dashboard.route("/delete/<exp_id>", methods=["POST"])
@limiter.limit("1 per second")
@login_required
def delete(exp_id):
    exp, role = load_entry(exp_id, "approved")
    if not records.can_delete(role, session["user_id"], exp):
        abort(403)
    database.delete_experience(exp_id)
    if str(exp["user_id"]) == session["user_id"]:
        return redirect("/dashboard")
    return redirect(f"/view/{exp['server_id']}?tab=staff")


@dashboard.route("/delete_pending/<exp_id>", methods=["POST"])
@limiter.limit("1 per second")
@login_required
def delete_pending(exp_id):
    exp = database.get_experience(exp_id)
    if not exp or exp.get("status") != "pending":
        abort(404)
    if str(exp["user_id"]) != session["user_id"]:
        abort(403)
    database.delete_experience(exp_id)
    return redirect("/dashboard?tab=requests")


def set_pinned(exp_id, pinned):
    user_id = session["user_id"]
    exp = database.get_experience(exp_id)
    if not exp or str(exp["user_id"]) != user_id:
        abort(404)
    if not records.is_premium(user_id):
        abort(403, ("Premium only", "Pinning a role is a Premium feature."))
    database.update_experience(exp_id, {"is_pinned": pinned})
    return redirect("/dashboard")


@dashboard.route("/pin/<exp_id>", methods=["POST"])
@limiter.limit("1 per second")
@login_required
def pin(exp_id):
    return set_pinned(exp_id, True)


@dashboard.route("/unpin/<exp_id>", methods=["POST"])
@limiter.limit("1 per second")
@login_required
def unpin(exp_id):
    return set_pinned(exp_id, False)
