import copy
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.update(
    SECRET_KEY="test",
    PORT="5050",
    CLIENT_ID="1",
    CLIENT_SECRET="x",
    REDIRECT_URI="https://servercv.test/dashboard",
    BOT_TOKEN="x",
    FIREBASE_CRED="x",
    DATABASE_URL="https://db.invalid",
    PAYPAL_API_BASE="https://paypal.invalid",
    PAYPAL_CLIENT_ID="paypal-client",
    PAYPAL_CLIENT_SECRET="x",
    PREMIUM_PRICE="9.99",
    PREMIUM_SERVERS="900",
)


class FakeReference:
    def __init__(self, data, path, child=None):
        self.data, self.path, self.child = data, path, child

    def _node(self, create=False):
        node = self.data
        for part in filter(None, self.path.split("/")):
            if part not in node:
                if not create:
                    return None
                node[part] = {}
            node = node[part]
        return node

    def get(self):
        node = copy.deepcopy(self._node())
        if self.child:
            name, value = self.child
            return {k: v for k, v in (node or {}).items() if v.get(name) == value}
        return node

    def order_by_child(self, name):
        return FakeReference(self.data, self.path, (name, None))

    def equal_to(self, value):
        return FakeReference(self.data, self.path, (self.child[0], value))

    def update(self, fields):
        node = self._node(create=True)
        node.update(fields)
        for key in [k for k, v in node.items() if v is None]:
            del node[key]

    def set(self, value):
        *parents, key = filter(None, self.path.split("/"))
        FakeReference(self.data, "/".join(parents))._node(create=True)[key] = value

    def push(self, value):
        node = self._node(create=True)
        node[f"-push{len(node):04d}"] = value

    def delete(self):
        *parents, key = filter(None, self.path.split("/"))
        (FakeReference(self.data, "/".join(parents))._node() or {}).pop(key, None)


class FakeDatabase:
    def __init__(self, data=None):
        self.data = data or {}

    def reference(self, path):
        return FakeReference(self.data, path)


@pytest.fixture
def db(monkeypatch):
    import database
    import discord_api

    mem = FakeDatabase()
    monkeypatch.setattr(database, "reference", mem.reference)
    monkeypatch.setattr(discord_api, "get_guild", lambda server_id: None)
    discord_api._guild_cache.clear()
    return mem


@pytest.fixture
def client(db):
    import main

    main.app.config.update(TESTING=True, RATELIMIT_ENABLED=False)
    main.limiter.enabled = False
    return main.app.test_client()
