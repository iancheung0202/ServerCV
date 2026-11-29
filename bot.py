import asyncio
import logging
import os
import signal
import sys
import time

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

import database
import records

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

SITE = os.environ["REDIRECT_URI"].split("/dashboard")[0].rstrip("/")
REPO_DIR = os.path.dirname(os.path.abspath(__file__))
# Cogs shared with the Fischl bot, mounted next to this repo.
SHARED_COGS = os.path.join(os.path.dirname(REPO_DIR), "Fischl", "shared", "Utility")
STATUS_CHANNEL_ID = 1036314355169513482
PENDING, APPROVED, REJECTED = 0xF0B232, 0x23A55A, 0xF23F43


def answer(action, exp_id, role, user_id):
    """Approve or reject a request for a staff member. Returns what to tell them."""
    exp = database.get_experience(exp_id)
    if not exp or exp.get("status") != "pending":
        return False, "This request was already answered or withdrawn."
    if not records.can_review(role, user_id, exp):
        if role == "Administrator":
            return False, "Only the server owner can answer this request."
        return False, "Only the server owner and administrators can answer requests."
    if action == "approve":
        records.approve(exp_id, user_id)
        return True, f"Approved by <@{user_id}>"
    database.delete_experience(exp_id)
    return True, f"Rejected by <@{user_id}>"


def request_embed(exp_id, exp):
    e = records.decorate(exp_id, exp)
    embed = discord.Embed(
        title=f"{e['role_title']} at {e['server_name']}",
        description=f"<@{e['user_id']}> asks this server to confirm a staff role.",
        colour=PENDING,
    )
    embed.add_field(name="Start", value=e["start_text"])
    embed.add_field(name="End", value=e["end_text"] or "Still active")
    embed.add_field(name="Rank", value=e["rank_label"])
    if e.get("description"):
        embed.add_field(
            name="What they do", value=e["description"][:1024], inline=False
        )
    return embed


def record_embed(user, exps):
    lines = [
        f"**{e['role_title']}**, {e['server_name']}\n"
        f"{e['start_text']} to {e['end_text'] or 'now'}, {e['tenure']}"
        for e in exps[:10]
    ]
    embed = discord.Embed(
        title=f"{user.display_name}'s staff record",
        description="\n\n".join(lines) or "No confirmed staff roles yet.",
        colour=int(exps[0]["colour"][1:], 16) if exps else PENDING,
    )
    embed.set_thumbnail(url=user.display_avatar.url)
    if len(exps) > 10:
        embed.set_footer(text=f"{len(exps) - 10} more on the full record")
    return embed


class ReviewButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"cv:(?P<action>approve|reject):(?P<exp_id>[0-9a-f-]{36})",
):
    def __init__(self, action, exp_id):
        approve = action == "approve"
        super().__init__(
            discord.ui.Button(
                label="Approve" if approve else "Reject",
                style=discord.ButtonStyle.green if approve else discord.ButtonStyle.red,
                custom_id=f"cv:{action}:{exp_id}",
            )
        )
        self.action, self.exp_id = action, exp_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["action"], match["exp_id"])

    async def callback(self, interaction):
        guild = await interaction.client.fetch_guild(interaction.guild_id)
        if guild.owner_id == interaction.user.id:
            role = "Server Owner"
        elif interaction.permissions.administrator:
            role = "Administrator"
        else:
            role = "Member"
        done, message = await asyncio.to_thread(
            answer, self.action, self.exp_id, role, str(interaction.user.id)
        )
        if not done:
            await interaction.response.send_message(message, ephemeral=True)
            return
        embed = interaction.message.embeds[0]
        embed.colour = APPROVED if self.action == "approve" else REJECTED
        embed.add_field(name="Answer", value=message, inline=False)
        await interaction.response.edit_message(embed=embed, view=None)


class Requests(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.started = False
        self.listener = database.reference("Experiences").listen(self.on_change)

    def cog_unload(self):
        self.listener.close()

    def on_change(self, event):
        # The first event is the whole node. After that, a put at /<id> is a new request.
        if not self.started:
            self.started = True
            return
        exp_id = event.path.strip("/")
        exp = event.data
        if event.event_type != "put" or not exp_id or "/" in exp_id:
            return
        if isinstance(exp, dict) and exp.get("status") == "pending":
            asyncio.run_coroutine_threadsafe(self.notify(exp_id, exp), self.bot.loop)

    async def notify(self, exp_id, exp):
        config = await asyncio.to_thread(
            database.get_notification_config, exp.get("server_id")
        )
        if not config.get("notification_channel"):
            return
        view = discord.ui.View(timeout=None)
        view.add_item(ReviewButton("approve", exp_id))
        view.add_item(ReviewButton("reject", exp_id))
        view.add_item(
            discord.ui.Button(label="Edit first", url=f"{SITE}/view/{exp['server_id']}")
        )
        role_id = config.get("notification_role")
        try:
            channel = await self.bot.fetch_channel(int(config["notification_channel"]))
            await channel.send(
                content=f"<@&{role_id}>" if role_id else None,
                embed=request_embed(exp_id, exp),
                view=view,
            )
        except discord.HTTPException:
            logging.warning("Could not post request %s to its channel", exp_id)

    @app_commands.command(
        name="setup", description="Choose where new staff role requests are posted"
    )
    @app_commands.describe(channel="Channel for requests", role="Role to ping")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def setup(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        role: discord.Role | None = None,
    ):
        server_id = str(interaction.guild_id)
        try:
            await self.bot.get_partial_messageable(channel.id).send(
                f"Staff role requests for this server will be posted here. "
                f"Its staff page is {SITE}/s/{server_id}"
            )
        except discord.HTTPException:
            await interaction.response.send_message(
                f"I can't send messages in {channel.mention}. Check my permissions there.",
                ephemeral=True,
            )
            return
        config = {"notification_channel": str(channel.id)}
        if role:
            config["notification_role"] = str(role.id)
        await asyncio.to_thread(database.set_notification_config, server_id, config)
        ping = f" and ping {role.mention}" if role else ""
        await interaction.response.send_message(
            f"Requests will be posted in {channel.mention}{ping}.", ephemeral=True
        )

    @app_commands.command(
        name="cv", description="Show someone's confirmed staff record"
    )
    @app_commands.describe(user="Whose record to show")
    async def cv(self, interaction: discord.Interaction, user: discord.User):
        exps = await asyncio.to_thread(records.approved_for_user, str(user.id))
        person = await asyncio.to_thread(records.brief, str(user.id))
        view = discord.ui.View()
        view.add_item(
            discord.ui.Button(label="Full record", url=f"{SITE}/u/{person['slug']}")
        )
        await interaction.response.send_message(
            embed=record_embed(user, exps),
            view=view if exps else discord.utils.MISSING,
            allowed_mentions=discord.AllowedMentions.none(),
        )


class ServerCV(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix="cv!",
            intents=discord.Intents.none(),
            help_command=None,
            member_cache_flags=discord.MemberCacheFlags.none(),
            chunk_guilds_at_startup=False,
        )

    async def setup_hook(self):
        self.loop.add_signal_handler(
            signal.SIGTERM, lambda: self.loop.create_task(self.close())
        )
        self.add_dynamic_items(ReviewButton)
        await self.add_cog(Requests(self))
        if os.path.isdir(SHARED_COGS):
            sys.path.insert(0, os.path.dirname(REPO_DIR))
            for name in sorted(os.listdir(SHARED_COGS)):
                if name.endswith(".py"):
                    await self.load_extension(f"Fischl.shared.Utility.{name[:-3]}")
                    logging.info("Loaded %s", name)
        await self.tree.sync()

    async def on_ready(self):
        logging.info("%s is online in %s servers", self.user, len(self.guilds))
        now = int(time.time())
        try:
            await self.get_partial_messageable(STATUS_CHANNEL_ID).send(
                embed=discord.Embed(
                    title="Bot Online",
                    description=f"<t:{now}:D> <t:{now}:t>\ndiscord.py {discord.__version__}",
                    colour=APPROVED,
                )
            )
        except discord.HTTPException:
            logging.warning("Could not post to the status channel")


if __name__ == "__main__":
    ServerCV().run(os.environ["BOT_TOKEN"], log_handler=None)
