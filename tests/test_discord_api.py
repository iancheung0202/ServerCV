import discord_api


class Reply:
    status_code = 200

    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body

    def raise_for_status(self):
        pass


def test_user_guilds_are_keyed_by_id_and_cached(monkeypatch):
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        return Reply([{"id": "900", "name": "Minecraft"}])

    monkeypatch.setattr(discord_api.requests, "get", get)
    assert discord_api.get_user_guilds("token-a") == {
        "900": {"id": "900", "name": "Minecraft"}
    }
    discord_api.get_user_guilds("token-a")
    assert len(calls) == 1


def test_guild_lookup_is_cached(monkeypatch):
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        return Reply({"id": "901", "name": "Minecraft"})

    monkeypatch.setenv("BOT_TOKEN", "bot")
    monkeypatch.setattr(discord_api.requests, "get", get)
    discord_api._guild_cache.clear()
    assert discord_api.get_guild("901")["name"] == "Minecraft"
    discord_api.get_guild("901")
    assert len(calls) == 1
    assert discord_api.get_guild("not-a-number") is None
