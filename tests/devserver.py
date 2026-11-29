# Local preview from a JSON export of the database:
#   python tests/devserver.py export.json 5050 [user_id to be logged in as]
import json
import sys

import conftest
from flask import session

import database
import discord_api
import main

data = json.load(open(sys.argv[1]))
database.reference = conftest.FakeDatabase(data).reference
discord_api.get_guild = lambda server_id: None

if len(sys.argv) > 3:
    user_id = sys.argv[3]
    guilds = {
        exp["server_id"]: {
            "id": exp["server_id"],
            "name": exp["server_name"],
            "icon": exp.get("server_icon"),
            "owner": exp.get("requester_role") == "Server Owner",
            "permissions": "8",
        }
        for exp in data["Experiences"].values()
        if exp["user_id"] == user_id
    }
    discord_api.get_user_guilds = lambda token: guilds

    @main.app.before_request
    def log_in():
        session.update(user_id=user_id, discord_token="preview")


main.limiter.enabled = False
main.app.config.update(TEMPLATES_AUTO_RELOAD=True, SESSION_COOKIE_SECURE=False)
main.app.run(port=int(sys.argv[2]))
