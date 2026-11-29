"""The made-up record shown on the landing page. No real user or server appears here.

Dates are offsets from the current month, so the example never looks stale.
"""

import records

PERSON = {
    "name": "John",
    "username": "john",
    "colour": "#5865f2",
    "avatar": "/img/john.svg",
    "banner": "#4e6e58",
}
PETER = {"name": "Peter", "colour": "#f0b232", "avatar": "/img/peter.svg", "slug": ""}
EMMA = {"name": "Emma", "colour": "#eb459e", "avatar": "/img/emma.svg", "slug": ""}
MINECRAFT = ("Minecraft", "/img/minecraft.png")
GENSHIN = ("Genshin Impact Official", "/img/genshin.png")

# (server, role, rank, months ago started, months ago ended, approver, what they do)
ROLES = [
    (
        MINECRAFT,
        "Head Moderator",
        "Administrator",
        31,
        None,
        PETER,
        "Runs the mod team of 14 and the weekend build contests.",
    ),
    (
        GENSHIN,
        "Event Host",
        "Moderator",
        14,
        None,
        EMMA,
        "Hosts the Friday co-op nights and keeps the event calendar.",
    ),
    (
        MINECRAFT,
        "Trial Moderator",
        "Moderator",
        39,
        31,
        PETER,
        "Answered questions in the help channels.",
    ),
    (
        GENSHIN,
        "Helper",
        "Moderator",
        22,
        14,
        EMMA,
        "Welcomed new members and pointed them to the guides.",
    ),
]


def month_ago(months):
    index = records.now_index() - months
    return {"month": str(index % 12 + 1), "year": str(index // 12)}


def role(n, row):
    (server, icon), title, rank, started, ended, approver, about = row
    start, end = month_ago(started), month_ago(ended) if ended else {}
    exp = records.decorate(
        f"example-{n}",
        {
            "server_id": server,
            "server_name": server,
            "role_title": title,
            "requester_role": rank,
            "description": about,
            "start_month": start["month"],
            "start_year": start["year"],
            "end_month": end.get("month"),
            "end_year": end.get("year"),
            "approved_by": approver["name"],
            "status": "approved",
        },
    )
    exp.update(
        icon=icon,
        approver=approver,
    )
    return exp


def landing():
    exps = [role(n, row) for n, row in enumerate(ROLES)]
    return {
        "person": PERSON,
        "current": [e for e in exps if e["active"]],
        "past": [e for e in exps if not e["active"]],
        "timeline": records.timeline(exps),
        "summary": records.summary(exps),
        "request": exps[1],
    }
