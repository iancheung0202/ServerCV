import re
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import database
import discord_api

MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]
RANKS = ["Server Owner", "Administrator", "Moderator"]
RANK_LABEL = {
    "Server Owner": "Owner",
    "Administrator": "Administrator",
    "Moderator": "Moderator",
}
RANK_COLOUR = {
    "Server Owner": "#f1c40f",
    "Administrator": "#e74c3c",
    "Moderator": "#3498db",
}
OTHER_COLOUR = "#1abc9c"

EXPERIENCE_LIMIT_FREE = 5
DESCRIPTION_LIMIT_FREE = 200
DESCRIPTION_LIMIT_PREMIUM = 3000
ROLE_TITLE_LIMIT = 60
FIRST_YEAR = 2015
SOCIAL_LIMIT_FREE = 3
SOCIAL_LIMIT_PREMIUM = 10
SLUG = re.compile(r"^(?=.*[a-zA-Z_])[a-zA-Z0-9_]{2,32}$")

SOCIAL_NAMES = {
    "github.com": "GitHub",
    "linkedin.com": "LinkedIn",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
    "instagram.com": "Instagram",
    "twitter.com": "X",
    "x.com": "X",
    "twitch.tv": "Twitch",
    "tiktok.com": "TikTok",
    "discord.gg": "Discord",
    "discord.com": "Discord",
    "reddit.com": "Reddit",
}


def user_slug(user_id, user):
    if user and user.get("premium") and user.get("vanity_url"):
        return user["vanity_url"]
    return user_id


def brief(user_id):
    user = database.get_user(user_id) or {}
    username = user.get("username") or "Unknown user"
    name = user.get("global_name") or username
    return {
        "id": user_id,
        "name": name,
        "username": username,
        "slug": user_slug(user_id, user),
        "avatar": discord_api.avatar_url(user_id, user.get("avatar")),
        "colour": discord_api.tile_colour(user_id),
        "known": bool(user),
    }


def safe_links(links):
    out = []
    for link in links or []:
        if not isinstance(link, str) or len(link) > 200:
            continue
        p = urlparse(link.strip())
        if p.scheme != "https" or not p.hostname:
            continue
        host = p.hostname.lower().removeprefix("www.")
        out.append({"url": p.geturl(), "label": SOCIAL_NAMES.get(host, host)})
    return out


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def month_index(month, year):
    m, y = _int(month), _int(year)
    if not y or not m or not 1 <= m <= 12:
        return None
    return y * 12 + m - 1


def now_index():
    n = datetime.now(timezone.utc)
    return n.year * 12 + n.month - 1


def fmt_month(index):
    return f"{MONTHS[index % 12]} {index // 12}"


def fmt_tenure(months):
    months = max(1, months)
    y, m = divmod(months, 12)
    if y and m:
        return f"{y}y {m}m"
    return f"{y}y" if y else f"{m}m"


def rank_of(exp):
    role = exp.get("requester_role")
    return RANKS.index(role) if role in RANKS else len(RANKS)


def decorate(exp_id, exp):
    e = dict(exp)
    e["id"] = exp_id
    start = month_index(e.get("start_month"), e.get("start_year"))
    end = month_index(e.get("end_month"), e.get("end_year"))
    now = now_index()
    e["start_i"] = start if start is not None else now
    e["end_i"] = min(end, now) if end is not None else None
    e["active"] = end is None
    e["months"] = (e["end_i"] if e["end_i"] is not None else now) - e["start_i"]
    e["start_text"] = fmt_month(e["start_i"])
    e["end_text"] = fmt_month(e["end_i"]) if e["end_i"] is not None else None
    e["tenure"] = fmt_tenure(e["months"])
    e["rank"] = rank_of(e)
    e["rank_label"] = RANK_LABEL.get(e.get("requester_role"), "Staff")
    e["colour"] = RANK_COLOUR.get(e.get("requester_role"), OTHER_COLOUR)
    e["pinned"] = bool(e.get("is_pinned"))
    e["icon"] = discord_api.icon_url(e.get("server_id"), e.get("server_icon"))
    e["tile"] = discord_api.tile_colour(e.get("server_id"))
    e["server_name"] = e.get("server_name") or "Unknown server"
    e["role_title"] = e.get("role_title") or e["rank_label"]
    return e


def get(exp_id):
    exp = database.get_experience(exp_id)
    return decorate(exp_id, exp) if exp else None


def approved_for_user(user_id):
    found = database.get_user_experiences(user_id)
    out = [decorate(k, v) for k, v in found.items() if v.get("status") == "approved"]
    out.sort(key=lambda e: (not e["pinned"], not e["active"], e["rank"], e["start_i"]))
    return out


def approved_for_server(server_id):
    found = database.get_server_experiences(server_id)
    out = [decorate(k, v) for k, v in found.items() if v.get("status") == "approved"]
    out.sort(key=lambda e: (e["rank"], e["start_i"]))
    return out


def timeline(exps):
    if not exps:
        return None
    now = now_index()
    first_year = min(e["start_i"] for e in exps) // 12
    last_year = now // 12
    span = (last_year - first_year + 1) * 12
    origin = first_year * 12
    rows = []
    for e in sorted(exps, key=lambda e: e["start_i"]):
        end = e["end_i"] if e["end_i"] is not None else now
        rows.append(
            {
                "exp": e,
                "left": round((e["start_i"] - origin) / span * 100, 2),
                "width": round(max(end - e["start_i"] + 1, 1) / span * 100, 2),
            }
        )
    years = list(range(first_year, last_year + 1))
    step = 1 if len(years) <= 8 else 2 if len(years) <= 16 else 5
    return {
        "years": years,
        "step": step,
        "rows": rows,
        "now": round((now + 1 - origin) / span * 100, 2),
    }


def summary(exps):
    if not exps:
        return None
    now = now_index()
    first = min(e["start_i"] for e in exps)
    last = now if any(e["active"] for e in exps) else max(e["end_i"] for e in exps)
    counts = {}
    for e in exps:
        counts[e["rank_label"]] = counts.get(e["rank_label"], 0) + 1
    pills = [
        {
            "label": RANK_LABEL[r],
            "count": counts[RANK_LABEL[r]],
            "colour": RANK_COLOUR[r],
        }
        for r in RANKS
        if RANK_LABEL[r] in counts
    ]
    if "Staff" in counts:
        pills.append(
            {"label": "Staff", "count": counts["Staff"], "colour": OTHER_COLOUR}
        )
    return {
        "since": fmt_month(first),
        "span": fmt_tenure(last - first),
        "active": sum(e["active"] for e in exps),
        "servers": len({e.get("server_id") for e in exps}),
        "approvers": len({e.get("approved_by") for e in exps if e.get("approved_by")}),
        "pills": pills,
    }


ACTIONS = {
    "Initial Request Submission": ("request", "requested"),
    "Approved": ("approve", "approved"),
    "Rejected": ("remove", "rejected"),
    "Edited Pending": ("edit", "edited the request for"),
    "Edited Approved": ("edit", "edited"),
    "End Date Updated": ("end", "set an end date for"),
    "Deleted": ("remove", "deleted"),
}


def _changes(action, details, exp):
    d = details or {}
    out = []
    if d.get("role_title"):
        out.append(("Set the role to", str(d["role_title"])))
    start = month_index(d.get("start_month"), d.get("start_year"))
    if start is not None:
        out.append(("Set the start date to", fmt_month(start)))
    end = month_index(d.get("end_month"), d.get("end_year"))
    if end is not None:
        out.append(("Set the end date to", fmt_month(end)))
    elif "end_month" in d and action != "End Date Updated":
        out.append(("Marked as", "still active"))
    if d.get("description"):
        out.append(("With the note", str(d["description"])))
    if action == "Initial Request Submission" and d.get("requester_role"):
        out.append(
            (
                "Requester holds",
                RANK_LABEL.get(d["requester_role"], str(d["requester_role"])),
            )
        )
    return out


def audit(exps):
    entries = []
    for e in exps:
        history = e.get("history") or {}
        seen = set()
        for h in history.values():
            action = h.get("action")
            seen.add(action)
            kind, verb = ACTIONS.get(action, ("edit", "updated"))
            entries.append(
                {
                    "kind": kind,
                    "verb": verb,
                    "exp": e,
                    "ts": h.get("timestamp") or 0,
                    "actor": brief(h.get("user_id")),
                    "changes": _changes(action, h.get("details"), e),
                }
            )
        if "Initial Request Submission" not in seen and e.get("requested_at"):
            entries.append(
                {
                    "kind": "request",
                    "verb": "requested",
                    "exp": e,
                    "ts": e["requested_at"],
                    "actor": brief(e.get("user_id")),
                    "changes": [],
                }
            )
        if (
            "Approved" not in seen
            and e.get("approved_by")
            and e.get("status") == "approved"
        ):
            entries.append(
                {
                    "kind": "approve",
                    "verb": "approved",
                    "exp": e,
                    "ts": e.get("approved_at") or e.get("requested_at") or 0,
                    "actor": brief(e["approved_by"]),
                    "changes": [],
                }
            )
    for entry in entries:
        entry["owner"] = brief(entry["exp"].get("user_id"))
        entry["self"] = entry["actor"]["id"] == entry["owner"]["id"]
    entries.sort(key=lambda x: x["ts"], reverse=True)
    return entries


class Invalid(ValueError):
    pass


def is_premium(user_id):
    return bool((database.get_user(user_id) or {}).get("premium"))


def description_limit(user_id):
    return DESCRIPTION_LIMIT_PREMIUM if is_premium(user_id) else DESCRIPTION_LIMIT_FREE


def at_free_limit(user_id):
    if is_premium(user_id):
        return False
    return len(database.get_user_experiences(user_id)) >= EXPERIENCE_LIMIT_FREE


def clean_month(month, year, name):
    index = month_index(month, year)
    if index is None or not FIRST_YEAR * 12 <= index <= now_index():
        raise Invalid(f"The {name} date must be a month between {FIRST_YEAR} and now.")
    return index


def clean_end(form, start_index):
    if not form.get("end_month") and not form.get("end_year"):
        return {"end_month": None, "end_year": None}
    end = clean_month(form.get("end_month"), form.get("end_year"), "end")
    if end < start_index:
        raise Invalid("The end date is before the start date.")
    return {"end_month": str(end % 12 + 1), "end_year": str(end // 12)}


def clean_entry(form, owner_id):
    title = (form.get("role_title") or "").strip()
    if not 1 <= len(title) <= ROLE_TITLE_LIMIT:
        raise Invalid(f"The role title needs 1 to {ROLE_TITLE_LIMIT} characters.")
    description = (form.get("description") or "").strip()
    limit = description_limit(owner_id)
    if len(description) > limit:
        raise Invalid(f"The description is longer than {limit} characters.")
    start = clean_month(form.get("start_month"), form.get("start_year"), "start")
    return {
        "role_title": title,
        "description": description,
        "start_month": str(start % 12 + 1),
        "start_year": str(start // 12),
        **clean_end(form, start),
    }


def can_review(role, viewer_id, exp):
    if role == "Server Owner":
        return True
    if role != "Administrator":
        return False
    senior = exp.get("requester_role") in ("Server Owner", "Administrator")
    return not senior and str(exp["user_id"]) != viewer_id


def can_delete(role, viewer_id, exp):
    return str(exp["user_id"]) == viewer_id or (
        role == "Server Owner" and exp.get("status") == "approved"
    )


def create(user_id, guild, role, fields):
    exp = {
        **fields,
        "user_id": user_id,
        "server_id": guild["id"],
        "server_name": guild["name"],
        "server_icon": guild.get("icon"),
        "server_banner": guild.get("banner"),
        "requester_role": role,
        "status": "pending",
        "requested_at": time.time(),
    }
    exp = {k: v for k, v in exp.items() if v is not None}
    exp_id = database.create_experience(exp)
    database.add_history(exp_id, "Initial Request Submission", user_id, exp)
    return exp_id


def approve(exp_id, viewer_id):
    database.update_experience(
        exp_id,
        {"status": "approved", "approved_by": viewer_id, "approved_at": time.time()},
    )
    database.add_history(exp_id, "Approved", viewer_id)


def edit(exp_id, exp, viewer_id, fields):
    action = "Edited Approved" if exp["status"] == "approved" else "Edited Pending"
    database.update_experience(exp_id, fields)
    database.add_history(exp_id, action, viewer_id, fields)


def end(exp_id, viewer_id, fields):
    database.update_experience(exp_id, fields)
    database.add_history(exp_id, "End Date Updated", viewer_id, fields)


def pending_for_user(user_id):
    found = database.get_user_experiences(user_id)
    out = [decorate(k, v) for k, v in found.items() if v.get("status") == "pending"]
    out.sort(key=lambda e: -float(e.get("requested_at") or 0))
    return out


def for_server(server_id):
    found = database.get_server_experiences(server_id)
    out = [decorate(k, v) for k, v in found.items()]
    for e in out:
        e["user"] = brief(str(e["user_id"]))
    pending = [e for e in out if e["status"] == "pending"]
    approved = [e for e in out if e["status"] == "approved"]
    pending.sort(key=lambda e: -float(e.get("requested_at") or 0))
    approved.sort(key=lambda e: (not e["active"], e["rank"], e["start_i"]))
    return pending, approved


def social_limit(user_id):
    return SOCIAL_LIMIT_PREMIUM if is_premium(user_id) else SOCIAL_LIMIT_FREE


def clean_links(links, user_id):
    links = [link.strip() for link in links if link.strip()]
    if len(links) > social_limit(user_id):
        raise Invalid(f"You can add up to {social_limit(user_id)} links.")
    if len(safe_links(links)) != len(links):
        raise Invalid("Links must start with https:// and be under 200 characters.")
    return links


def clean_slug(slug, taken_by, own_id):
    """A custom link name, or "" to clear it. taken_by looks up who already has it."""
    slug = slug.strip()
    if not slug:
        return ""
    if not SLUG.match(slug):
        raise Invalid(
            "Custom links use 2 to 32 letters, numbers or underscores, "
            "with at least one letter."
        )
    if taken_by(slug) not in (None, own_id):
        raise Invalid("That custom link is already taken.")
    return slug
