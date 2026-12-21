"""NatsukiBot v3 — entry point (ROADMAP Phase 0 skeleton).

How this file works (quick tour for beginners):
1. ``setup_logging()`` runs FIRST so every later step can log to both the console
   and a rotating file under logs/bot.log. No print() anywhere in v3.
2. The bot token is read from the environment (.env), never hard-coded here.
3. ``NatsukiBot`` subclasses discord.ext.commands.Bot. Per project decision #1 we
   support SLASH COMMANDS ONLY; the prefix callable always returns no prefixes, so
   a text command can never fire even though Bot requires a prefix argument.
4. Cogs are loaded in ``setup_hook()`` by scanning cogs/*.py. Each load is wrapped
   in try/except: one broken cog logs loudly but the rest still load, so the bot
   starts degraded instead of not at all (docs/core_suggestions.md).
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

import discord
from discord.ext import commands
from logging.handlers import RotatingFileHandler

# This is supposed to fail loudly.
from dotenv import load_dotenv

# Phase 2 long-term lists (blacklist / whitelist / true Natsukians). Importing the store
# singleton here and calling get_store() inside setup_hook() eagerly validates that
# config/longterm_lists.json parses, so a corrupt file is logged once at startup instead
# of silently degrading every blacklist check later.
from utils.lists_store import DEFAULT_PATH, get_store

ROOT_DIR = Path(__file__).resolve().parent
LOG_FILE = ROOT_DIR / "logs" / "bot.log"
COGS_DIR = ROOT_DIR / "cogs"


def setup_logging() -> logging.Logger:
    """Configure console + rotating-file logging; call this before anything else."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root.addHandler(console)

    rotating = RotatingFileHandler(LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
    rotating.setFormatter(formatter)
    root.addHandler(rotating)
    return root


def discover_cogs() -> list[str]:
    """Return the names of cog modules in cogs/, sorted; __init__ is skipped."""
    return sorted(p.stem for p in COGS_DIR.glob("*.py") if p.stem != "__init__")


class NatsukiBot(commands.Bot):
    def __init__(self) -> None:
        # Minimal intents per ROADMAP Phase 0. message_content is a *sensitive*
        # intent: after enabling it here you MUST also toggle "Message Content
        # Intent" for this bot in the Discord Developer Portal (Bot section),
        # otherwise message payloads arrive with empty content.
        intents = discord.Intents.default()
        intents.message_content = True

        super().__init__(
            command_prefix=_no_prefix,  # slash-only bot; see module docstring
            intents=intents,
            help_command=None,  # no prefix commands exist — hide the default help
        )

    async def setup_hook(self) -> None:
        """Load every discovered cog; a single failure must not stop the others."""
        log = logging.getLogger(__name__)

        # Phase 2: touch the long-term-lists store once at startup so a corrupt or
        # unreadable config/longterm_lists.json is reported immediately (JsonStore logs
        # and falls back to safe defaults rather than crashing). Cheap — it's cached.
        try:
            get_store(DEFAULT_PATH)
            log.info("Long-term lists store ready (%s).", DEFAULT_PATH)
        except Exception:
            log.exception("Failed to initialise the long-term lists store.")

        for name in discover_cogs():
            try:
                await self.load_extension(f"cogs.{name}")
                log.info("Loaded cog: %s", name)
            except Exception:
                # exception() logs the full traceback; bot continues degraded.
                log.exception("Failed to load cog '%s' — continuing without it.", name)

        # Register our app commands with Discord itself as GLOBAL commands only
        # (project decision: no per-guild copies). Without this step the command tree
        # stays local to this process and typing "/" shows nothing — decorating a
        # method with @app_commands.command does NOT publish anything by itself.
        # NOTE: global commands can take up to ~1 hour to propagate after a change;
        # that delay is inherent to Discord's API, not something we can force faster.
        try:
            await self.tree.sync()
            log.info("Global slash-command sync requested (may take up to ~1h to appear everywhere).")
        except Exception:
            # A failed global sync must not kill the bot; retry on the next boot or via reload.
            log.exception("Global command sync failed — commands may be missing until Discord is retried.")

    async def on_ready(self) -> None:
        log = logging.getLogger(__name__)
        log.info(
            "Logged in as %s (id=%d); connected to %d guild(s).", self.user, self.user.id, len(self.guilds)
        )
        # Commands are registered globally only (in setup_hook) on purpose: no per-guild
        # copy+sync here, so a command change applies everywhere at once. The tradeoff is
        # Discord's ~1h global propagation delay after changes — the / menu updates by itself.


def _no_prefix(message: discord.Message, prefixes: list[str]) -> list[str]:
    """Never matches any prefix — v3 is slash-commands-only (decision #1)."""
    return []


async def main() -> None:
    setup_logging()
    log = logging.getLogger(__name__)

    if load_dotenv is not None:
        load_dotenv(ROOT_DIR / ".env")  # secrets live in .env, which is gitignored
    else:
        log.warning("python-dotenv not installed; relying on existing environment variables.")

    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        log.critical("DISCORD_TOKEN missing. Copy .env.example to .env and fill it in, then restart.")
        sys.exit(1)  # friendly exit instead of an obscure auth traceback

    bot = NatsukiBot()
    try:
        await bot.start(token)
    except discord.LoginFailure:
        # Bad/expired/revoked token in .env. One clear log line beats a raw traceback,
        # and exiting non-zero lets the caller (PyCharm/scripts) see it failed.
        log.critical("Invalid DISCORD_TOKEN — check the value in .env and that it belongs to this application.")
    except discord.PrivilegedIntentsRequired as exc:
        # Discord closed the gateway connection because privileged intents are not
        # enabled for this application (e.g. Message Content Intent). Same clean exit,
        # with instructions instead of a confusing traceback.
        log.critical(
            "Privileged intents not enabled in the Developer Portal (shard %s). "
            "Enable 'Message Content Intent' under Bot -> Privileged Intents, save, then restart.",
            exc.shard_id,
        )
    finally:
        # Release network resources however startup ended. Without this, an exception
        # escaping start() leaves the aiohttp connector open and asyncio logs a noisy
        # "Unclosed connector" error during interpreter shutdown (what you saw earlier).
        if not bot.is_closed():
            await bot.close()

    sys.exit(1)  # every handler above logged its own message; just exit non-zero cleanly


if __name__ == "__main__":
    asyncio.run(main())