"""Core cog — identity, presence and housekeeping commands (ROADMAP Phase 1).

Beginner tour of how this file fits together:

- A *cog* is a class decorated with ``commands.Cog`` that bundles related
  features into one unit. ``main.py`` scans ``cogs/*.py`` and calls
  ``await bot.load_extension("cogs.core")``, which runs the module-level
  ``setup()`` function at the bottom of this file; that adds an instance of
  ``Core`` to the running bot. From then on, every method marked with
  ``@app_commands.command`` becomes a slash command automatically.

- Commands here: ``/ping`` (health check), ``/cute``, ``/about_me``,
  ``/version`` and ``/bug_report`` (modal form → DMs the maintainer). Slash
  commands are registered globally only by main.py; propagation takes up to
  ~1 hour after a change, which is Discord's documented behaviour.

- Presence is *config-driven* instead of a hard-coded rotation: on startup the
  cog reads ``config/presence.json``, validates it (bad input falls back to
  safe defaults + a warning log), then rotates through the chosen category's
  texts every N seconds with a small asyncio background task. Other cogs can
  steer which category shows by calling ``set_activity_category()`` — they
  never touch this cog's internals.

- All errors are logged and answered with friendly messages; nothing here is
  allowed to crash the bot or leak internal details (like tracebacks) to users.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import time  # used in /ping for interaction round-trip timing (time.time())
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version as _dist_version
from pathlib import Path

# Directly used by /about_bot's short-timeout PyPI lookup; also a discord.py[voice] dependency.
import aiohttp
import discord  # bare module alias — the cog body uses discord.X (Embed, Color, Interaction, ui.Modal...)
from discord import app_commands
from discord.ext import commands

from utils.json_store import JsonStore
from utils.version import __version__

# Project root = the folder containing main.py (this file lives in cogs/).
ROOT_DIR = Path(__file__).resolve().parent.parent
PRESENCE_FILE = ROOT_DIR / "config" / "presence.json"

log = logging.getLogger("natsuki.cog.core")

# Fallback used when config/presence.json is missing or fails validation, so
# the bot can still start (and tells us loudly via a warning log).
DEFAULT_PRESENCE: dict[str, object] = {
    "rotation_interval_seconds": 60,
    "active_category": "default",
    "categories": {
        # 'default' must never be empty — it is the guaranteed last resort.
        "default": ["Watching over the literature club~"],
        "voice": [],   # e.g. set by a future music cog while audio plays
        "streaming": [],
    },
}

# Wholesome one-liners for /cute, shown at random. Per docs/DEV_TASKS.md this
# command is a tsundere denial: invoking it is equivalent to telling Natsuki she's
# cute, so the reply must NEVER be affirmative — it always denies being called
# cute, in her playful character voice (docs/PROJECT_BRIEF.md). Keep every line
# respectful and dignified toward Natsuki; edit freely.
TSUNDERE_DENIALS: list[str] = [
    "I'm NOT cute!!!",
    "C-c-cute?! Who said that?!",
    "D-don't get the wrong idea... I'm not cute at all!",
    "N-not that! A-and why would you think that...",
    "Y-you're just misunderstanding me...",
]

# How long a user must wait between /bug_report submissions (seconds).
BUG_REPORT_COOLDOWN_SECONDS = 60.0


class BugReportModal(discord.ui.Modal):
    """Two-field form shown when a user runs ``/bug_report``.

    A modal gives us structured input instead of relying on the user to cram
    everything into one message, and modals only work in guilds — which is
    exactly where bug reports belong (so we can record *where* it happened).
    """

    def __init__(self) -> None:
        super().__init__(title="Report a problem")

        self.description = discord.ui.TextInput(
            label="What went wrong?",
            style=discord.TextStyle.long,
            placeholder="Describe what you were doing and what happened...",
            max_length=2000,
        )
        # Optional on purpose: a short report shouldn't be blocked by extra fields.
        self.steps = discord.ui.TextInput(
            label="Anything else? (optional)",
            style=discord.TextStyle.paragraph,
            required=False,
            placeholder="Steps to reproduce, expected result, extra notes...",
            max_length=1000,
        )

        self.add_item(self.description)
        self.add_item(self.steps)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        """Deliver the report. Failures are logged server-side, never shown raw."""
        embed = (
            discord.Embed(
                title="🐛 Bug report",
                description=self.description.value,
                color=discord.Color.red(),
                timestamp=datetime.now(timezone.utc),
            )
            .add_field(name="Reporter", value=f"{interaction.user} ({interaction.user.id})", inline=False)
            .add_field(
                name="Guild",
                value=str(interaction.guild) if interaction.guild else "n/a (DM)",
                inline=True,
            )
            .add_field(
                name="Channel",
                value=interaction.channel.mention if interaction.channel else "n/a",
                inline=True,
            )
        )
        if self.steps.value:  # only show the optional field when it was filled in
            embed.add_field(name="Extra notes", value=self.steps.value, inline=False)

        recipient_id = os.getenv("BUG_REPORT_OWNER_ID", "").strip()
        if not recipient_id.isdigit():
            # No recipient configured → the report still matters; log it so the
            # maintainer can pick it up from logs even though no DM was sent.
            log.warning(
                "Bug report received but BUG_REPORT_OWNER_ID is unset/invalid; logging only: %s",
                embed.description,
            )
            await interaction.response.send_message("Thanks — your report was logged for review! 🙏", ephemeral=True)
            return

        try:
            # get_user checks the local cache first (free), fetch_user does a REST
            # call if we've never seen this user before.
            recipient = interaction.client.get_user(int(recipient_id)) or await interaction.client.fetch_user(
                int(recipient_id)
            )
            await recipient.send(embed=embed)
            log.info("Bug report delivered to %s from user %s", recipient.id, interaction.user.id)
            message = "Thanks — your report was sent to the maintainer! 🙏"
        except discord.HTTPException as exc:
            # The DM failed (maintainer has closed DMs, or bot is blocked). Don't
            # lie to the user and don't crash: log with full context instead.
            log.exception("Bug report DM delivery failed (report kept in logs): %s", exc)
            message = "Thanks — your report was logged, but delivery to the maintainer failed for now."

        await interaction.response.send_message(message, ephemeral=True)


# ----------------------------------------------------------------- about_bot helpers

# Fallback author credit shown by /about_bot when BOT_AUTHOR is not set in .env.
DEFAULT_AUTHOR_NAME = "Strawberry Mk.VI"

# Upper bound for the PyPI freshness lookups; a slow network must never hang the command.
PYPI_TIMEOUT_SECONDS = 4.0


def _version_key(version_text: str) -> tuple[int, ...]:
    """Turn '2.7.1' into (2, 7, 1) so versions can be compared with plain ``<``/``>=``."""
    return tuple(int(part) for part in re.findall(r"\d+", version_text)[:3])


def _installed_version(distribution: str) -> str | None:
    """Installed version of a pip package per its metadata, or None if unknown."""
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def _ffmpeg_version() -> str | None:
    """Best-effort ffmpeg version string from ``ffmpeg -version`` (None if unusable)."""
    try:
        completed = subprocess.run(
            ["ffmpeg", "-version"], capture_output=True, text=True, check=False, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"(\d+\.\d+(?:\.\d+)?)", completed.stdout)
    return match.group(1) if match else None


async def _pypi_latest(session: aiohttp.ClientSession, distribution: str) -> str | None:
    """Latest release version of *distribution* on PyPI (None if not found)."""
    async with session.get(f"https://pypi.org/pypi/{distribution}/json") as resp:
        if resp.status != 200:
            return None
        data = await resp.json()
    info = data.get("info") or {}
    version = info.get("version")
    return str(version) if version else None


class Core(commands.Cog):
    """Identity + housekeeping commands and the config-driven presence rotation."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        # Per-user timestamp of their last /bug_report submission (cooldown).
        self._last_bug_report: dict[int, float] = {}
        # Presence state — validated on startup, then kept in sync by the task below.
        self.presence_texts: list[str] = []

        self._store = JsonStore(PRESENCE_FILE, DEFAULT_PRESENCE)
        self._load_and_validate()

    # ------------------------------------------------------------------ config

    def _load_and_validate(self) -> None:
        """Read presence.json once and fall back to defaults on any bad input.

        Validation is defensive because a hand-edited JSON file is easy to get
        wrong; the bot must always start with *something* sensible on screen.
        """
        data = self._store.load()  # never raises: returns defaults if missing/corrupt
        problems: list[str] = []

        interval_raw = data.get("rotation_interval_seconds")
        try:
            interval = int(interval_raw)
            if not 5 <= interval <= 3600:
                raise ValueError(f"interval {interval} outside 5..3600 seconds")
            self.presence_interval = interval
        except (TypeError, ValueError):
            problems.append(
                f"'rotation_interval_seconds' is invalid ({interval_raw!r}); using "
                f"{DEFAULT_PRESENCE['rotation_interval_seconds']}"
            )
            self.presence_interval = int(DEFAULT_PRESENCE["rotation_interval_seconds"])

        categories = data.get("categories")
        if not isinstance(categories, dict) or not categories:
            problems.append("'categories' missing or empty; using fallback list")
            categories = DEFAULT_PRESENCE["categories"]

        # Keep only non-empty lists of clean strings so rotation never indexes junk.
        cleaned: dict[str, list[str]] = {}
        for name, texts in categories.items():
            if isinstance(texts, list) and texts and all(isinstance(t, str) and t.strip() for t in texts):
                cleaned[name] = [str(t).strip() for t in texts]

        if not cleaned.get("default"):
            problems.append("'default' category empty/invalid; guaranteed fallback restored")
            cleaned["default"] = list(DEFAULT_PRESENCE["categories"]["default"])  # type: ignore[list-item]
        self.presence_categories = cleaned

        # The startup category must exist and have texts, otherwise pick 'default'.
        active_raw = data.get("active_category")
        if not (isinstance(active_raw, str) and active_raw in cleaned):
            problems.append(f"'active_category' {active_raw!r} unknown; defaulting to 'default'")
            self.presence_category = "default"
        else:
            self.presence_category = active_raw

        if problems:
            log.warning("presence.json had issues (using fallbacks): %s", "; ".join(problems))
        else:
            log.debug("Presence config loaded from %s", PRESENCE_FILE)

    def set_activity_category(self, category: str) -> None:
        """Switch the presence to *category* without a full restart.

        This is the public API other cogs use (e.g. a future music cog calling it
        when audio starts/ends). Unknown categories are ignored with a warning;
        callers never need to know how presence is stored internally. The choice
        is persisted so a restart resumes the same mode instead of resetting.
        """
        if category not in self.presence_categories:
            log.warning("set_activity_category called for unknown category %r; ignoring.", category)
            return
        self.presence_category = category

        data = self._store.load()
        data["active_category"] = category
        try:
            self._store.save(data)  # JsonStore.save is atomic (see utils/json_store.py)
        except OSError as exc:
            log.error("Could not persist active_category=%s to disk: %s", category, exc)

    async def _presence_worker(self) -> None:
        """Rotate the activity text forever; cancelled cleanly in cog_unload."""
        await self.bot.wait_until_ready()  # guild cache etc. is ready by now
        log.info(
            "Presence rotation started (category=%r, every %ss).",
            self.presence_category,
            self.presence_interval,
        )

        while True:
            texts = self.presence_categories.get(self.presence_category) or [
                "Watching over the literature club~"  # ultimate safety net
            ]
            activity_text = random.choice(texts)

            try:
                if self.presence_category == "streaming":
                    await self.bot.change_presence(
                        activity=discord.SteamStreamingActivity(
                            name=activity_text,
                            url="https://twitch.tv/natsuki",  # placeholder stream URL — edit freely
                        )
                    )
                else:
                    kind = discord.ActivityType.listening if self.presence_category == "default" else (
                        discord.ActivityType.watching if self.presence_category == "streaming"
                        else discord.ActivityType.playing
                    )
                    await self.bot.change_presence(activity=discord.Activity(type=kind, name=activity_text))
            except discord.HTTPException as exc:
                # Rate limits or a blip of network shouldn't stop the loop — retry next cycle.
                log.warning("Presence update failed (%s); will retry next cycle.", exc)

            try:
                await asyncio.sleep(self.presence_interval)
            except asyncio.CancelledError:
                # cog_unload() cancelled us — exit quietly instead of erroring out.
                return

    def cog_load(self) -> None:
        """Called by discord.py right after the cog is added to a running bot."""
        self._presence_task = asyncio.create_task(self._presence_worker())

    def cog_unload(self) -> None:
        """Stop the background task when the cog is removed (hot reloads, shutdown)."""
        if hasattr(self, "_presence_task"):
            self._presence_task.cancel()

    # ------------------------------------------------------------- commands

    @app_commands.command(name="ping", description="Check how fast the bot is responding.")
    async def ping(self, interaction: discord.Interaction) -> None:
        """Report two honest latency figures for the current response."""
        # Gateway heartbeat: the time between Discord's acks on the websocket.
        gateway_ms = int(self.bot.latency * 1000) if self.bot.latency else 0

        # Interaction round-trip: an interaction id is a snowflake, so we can
        # recover when Discord created it and measure how long until now. This
        # includes network + our own processing, which is what users actually feel.
        try:
            round_trip_ms = (time.time() - discord.utils.snowflake_time(interaction.id).timestamp()) * 1000
        except Exception:  # defensive; should never happen for a valid interaction id
            round_trip_ms = gateway_ms

        embed = discord.Embed(
            title="🏓 Pong!",
            description=(
                f"Gateway heartbeat: **{gateway_ms} ms**\n"
                f"Interaction round-trip: **{round_trip_ms:.0f} ms**"
            ),
            color=discord.Color.blurple(),
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="cute", description="Do NOT call me cute!!")
    async def cute(self, interaction: discord.Interaction) -> None:
        """Tsundere denial per docs/DEV_TASKS.md: invoking /cute is equivalent to
        telling Natsuki she's cute, so the reply always denies it — one line from
        ``TSUNDERE_DENIALS`` at random, never anything else.
        """
        # TSUNDERE_DENIALS must stay non-empty; this guard only exists so a future
        # edit can't accidentally empty the list and crash on random.choice().
        if not TSUNDERE_DENIALS:
            await interaction.response.send_message("...I'm not cute!!")
            return
        await interaction.response.send_message(content=random.choice(TSUNDERE_DENIALS))

    @app_commands.command(name="about_me", description="Who is Natsuki?")
    async def about_me(self, interaction: discord.Interaction) -> None:
        """Show a respectful 'about' card for Natsuki (name variants per project rules)."""
        embed = discord.Embed(
            title="Natsuki — Literature Club",
            description=(
                "A cheerful member of the literature club with a passion for manga, "
                "cupcakes and cute things. She takes her writing seriously and always "
                "gives it her all."
            ),
            color=discord.Color.pink(),
        )
        embed.add_field(
            name="Also known as",
            value="ナツキ · 菜月 · ناتسوكي",  # respectful name variants per project rules
            inline=False,
        )
        # Gentle nudge toward the right command (docs/DEV_TASKS.md): /about_bot is
        # about the bot itself, so a typo here should point users to it.
        embed.set_footer(text="Looking for info about the bot? Try /about_bot")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="about_bot", description="Show the bot, its author and runtime info.")
    async def about_bot(self, interaction: discord.Interaction) -> None:
        """Self-description per docs/DEV_TASKS.md: author credit from .env (BOT_AUTHOR),
        every relevant module's installed version — flagged ``(outdated)`` when PyPI has a
        newer release and ``(unknown)`` when we can't determine it — plus the support
        server link.

        Local versions are always known offline; the network lookups only add freshness
        flags, run in parallel under one short timeout, and any failure degrades to plain
        unflagged versions instead of erroring out.
        """
        # 1) Versions we can read locally without touching the network.
        local_versions: dict[str, str | None] = {
            "Python": sys.version.split()[0],  # the running interpreter is always known
            "discord.py": _installed_version("discord.py"),
            "yt-dlp": _installed_version("yt-dlp"),
        }

        # 2) Freshness flags from PyPI (pip packages only — ffmpeg has no registry entry,
        #    so we simply report its installed version or "unknown").
        latest: dict[str, str] = {}
        try:
            async with asyncio.timeout(PYPI_TIMEOUT_SECONDS):
                async with aiohttp.ClientSession() as session:
                    results = await asyncio.gather(
                        _pypi_latest(session, "discord.py"),
                        _pypi_latest(session, "yt-dlp"),
                        return_exceptions=True,  # one failed lookup shouldn't sink the other
                    )
            for name, result in zip(("discord.py", "yt-dlp"), results):
                if isinstance(result, BaseException) or not result:
                    continue  # lookup failed → show plain local version without a flag
                latest[name] = str(result)
        except TimeoutError:
            pass  # slow network — fall back to unflagged versions

        # ffmpeg's -version call is blocking subprocess work → keep it off the event loop.
        ffmpeg_version = await asyncio.to_thread(_ffmpeg_version)

        def version_line(name: str, installed: str | None) -> str:
            if not installed:
                return f"{name}: unknown"  # nothing we could determine — be honest
            flag = " (outdated)" if latest.get(name) and _version_key(installed) < _version_key(latest[name]) else ""
            return f"{name}: {installed}{flag}"

        version_lines = [version_line("Python", local_versions["Python"]),
                         version_line("discord.py", local_versions["discord.py"]),
                         version_line("yt-dlp", local_versions["yt-dlp"]),
                         f"ffmpeg: {ffmpeg_version or 'unknown'}"]  # no registry check exists for ffmpeg

        # 3) Author credit from settings (.env); fall back to the default name.
        author = os.getenv("BOT_AUTHOR", "").strip() or DEFAULT_AUTHOR_NAME

        # 4) Support server link from .env (accepts a full URL or a bare invite code).
        support_raw = os.getenv("SUPPORT_SERVER_INVITE", "").strip()
        if not support_raw:
            support_value = "*Not configured — set SUPPORT_SERVER_INVITE in .env*"
        elif support_raw.startswith(("http://", "https://")):
            support_value = f"[Join the support server]({support_raw})"
        else:
            # Bare invite code (e.g. 'natsuki') → build a clickable discord.gg link,
            # since linking to the raw code alone would not resolve anywhere.
            support_value = f"[Join the support server](https://discord.gg/{support_raw})"

        embed = discord.Embed(
            title="NatsukiBot",
            description=f"**v{__version__}** · by {author}",
            color=discord.Color.pink(),
        )
        embed.add_field(name="Bot Quick Info", value="\n".join(version_lines), inline=False)
        embed.add_field(name="Support Server", value=support_value, inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="bug_report", description="Send a bug report to the maintainer.")
    @app_commands.checks.cooldown(1, BUG_REPORT_COOLDOWN_SECONDS, key=lambda i: (i.user.id))
    async def bug_report(self, interaction: discord.Interaction) -> None:
        """Open the two-field form; submission is delivered as a DM to the maintainer.

        ``@app_commands.checks.cooldown`` handles spam protection for us and
        automatically replies with the remaining wait time when it triggers.
        """
        try:
            await interaction.response.send_modal(BugReportModal())
        except discord.HTTPException as exc:
            # Modals can't be shown in DMs; log instead of crashing.
            log.exception("Could not open bug report modal for user %s: %s", interaction.user.id, exc)
            await interaction.followup.send(
                "Couldn't open the report form here — please try again in a server channel.", ephemeral=True
            )

    @app_commands.command(name="version", description="Show the bot version and runtime info.")
    async def version(self, interaction: discord.Interaction) -> None:
        """Report versions of everything that matters when debugging.

        Three sources, each with its own failure mode:
          - ``utils.version.__version__`` — this rewrite's semantic version;
          - ``importlib.metadata`` — the installed *discord.py* distribution version (works even for nightlies); falls back to the module attribute if dist-info is missing.
          - ``sys.version`` / ``platform.platform()`` — plain interpreter and OS info.
        """
        try:
            discord_py_version = _dist_version("discord.py")
        except PackageNotFoundError:
            discord_py_version = getattr(discord, "__version__", "unknown")

        embed = discord.Embed(
            title="Bot version info",
            description=(
                f"**NatsukiBot v3:** {__version__}\n"
                f"**discord.py:** {discord_py_version}"
            ),
            color=discord.Color.blurple(),
        )
        embed.add_field(
            name="Runtime",
            value=f"Python {sys.version.split()[0]} on {platform.platform()}",
            inline=False,
        )
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot) -> None:
    """Entry point called by main.py when loading this extension.

    Since discord.py 2.0 both hooks are coroutines: the loader does
    ``await setup(self)``, and ``bot.add_cog()`` must be awaited too —
    otherwise the cog is created as an un-awaited coroutine object.
    """
    await bot.add_cog(Core(bot))