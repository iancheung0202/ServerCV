import datetime
import logging
import os
import signal
import sys
import time

import discord
from discord.ext import commands

ENTRYPOINT = os.path.abspath(__file__)
REPO_DIR = os.path.dirname(os.path.dirname(ENTRYPOINT))
PARENT_DIR = os.path.dirname(REPO_DIR)
os.chdir(REPO_DIR)
# Running this file puts bot/ first on sys.path, which would shadow the bot package.
sys.path[:] = [REPO_DIR] + [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(ENTRYPOINT)]

import utils.firebase  # noqa: F401  (initialises the default Firebase app)
from config.settings import BOT_TOKEN

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)

STATUS_CHANNEL_ID = 1036314355169513482
EXTENSION_DIRS = ["bot", "../Fischl/shared/Utility"]


class ServerCV(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix="cv!",
            intents=discord.Intents.none(),
            application_id=1442408515137441832,
            help_command=None,
            member_cache_flags=discord.MemberCacheFlags.none(),
            chunk_guilds_at_startup=False,
        )

    async def setup_hook(self):
        self.loop.add_signal_handler(
            signal.SIGTERM, lambda: self.loop.create_task(self.close())
        )
        if PARENT_DIR not in sys.path:
            sys.path.insert(0, PARENT_DIR)

        for directory in EXTENSION_DIRS:
            for path, _, files in os.walk(directory):
                for name in files:
                    full_path = os.path.join(path, name)
                    if not name.endswith(".py") or os.path.abspath(full_path) == ENTRYPOINT:
                        continue
                    extension = os.path.normpath(full_path).replace(os.sep, ".")[:-3].lstrip(".")
                    await self.load_extension(extension)
                    logging.info(f"Loaded {extension}")

        await self.tree.sync()

    async def on_ready(self):
        logging.info(f"{self.user} has connected to Discord!")
        chn = self.get_channel(STATUS_CHANNEL_ID)
        if chn is None:
            return
        new = int(time.time())
        embed = discord.Embed(
            title="<a:online:1417419326582947860> Bot Online",
            description=f"**Date:** <t:{new}:D>\n**Time:** <t:{new}:t>\n\n**Servers in:** {len(self.guilds)}\n**Discord Version:** {discord.__version__}",
            colour=0x7BE81B,
        )
        embed.timestamp = datetime.datetime.now(datetime.timezone.utc)
        await chn.send(embed=embed)


if __name__ == "__main__":
    ServerCV().run(BOT_TOKEN, log_handler=None)
