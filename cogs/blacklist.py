"""Blacklist management commands (ROADMAP Phase 2, PHASE_2_PLAN.md §3–§4).

How this cog works (quick tour for beginners):
1. ``setup(bot)`` runs when main.py loads the module via its cogs/*.py scan. It only
   stores a reference to the bot — every @app_commands.command / @app_commands.check
   decorated method attaches itself automatically, no manual registration needed.
2. All management commands are gated by _only_bot_owner(): unless BOT_OWNER_ID in .env
   matches the invoking user's ID the check fails and the command never runs (fail-closed:
   if BOT_OWNER_ID is unset/invalid, NOBODY can manage the blacklist).
3. State lives entirely in utils/lists_store.py (config/longterm_lists.json); this file
   only translates slash-command arguments into store calls and formats replies. The
   gate that actually BLOCKS blacklisted users from other commands lives in
   utils/checks.not_blacklisted() — it is applied to every public command separately.

Per ROADMAP these are owner-only (the plan's command table leaves the gate unspecified;
we chose the stricter reading). If the DEV later wants True Natsukians to help moderate,
swap _only_bot_owner for a predicate that also accepts store.is_true_natsukian().
"""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from utils.lists_store import get_store
from utils.owner import get_owner_id

logger = logging.getLogger(__name__)

# How many blacklist entries to show per page of /blacklist_list. Five keeps each reply
# short enough for Discord's 2000-character limit even with long reasons; a user can walk
# backwards/forwards with the page argument if there are more entries than fit on one page.
_ENTRIES_PER_PAGE = 5


def _only_bot_owner() -> app_commands.Check[discord.Interaction]:
    """Predicate factory: True only when the invoker is the configured bot owner."""

    async def predicate(interaction: discord.Interaction) -> bool:
        owner_id = get_owner_id()
        if owner_id is None or interaction.user.id != owner_id:
            # Friendly denial (same style as utils.checks.not_blacklisted): tell the user
            # plainly instead of leaving them wondering why nothing happened.
            await interaction.response.send_message(
                "🔒 Only the bot's DEV may manage the blacklist.", ephemeral=True
            )
            return False
        return True

    return app_commands.check(predicate)


class BlacklistCog(commands.Cog):
    """Slash commands for managing config/longterm_lists.json's blacklist."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot  # kept for symmetry with other cogs; unused so far.

    @staticmethod
    def _format_entry(index: int, uid: int, reason: str | None) -> str:
        """One numbered line of /blacklist_list output."""
        return f"{index:>2}. <@{uid}> — {reason or '(no reason given)'}"

    @app_commands.command(name="blacklist_add", description="Add a user to the bot-wide blacklist.")
    @app_commands.describe(
        user="Who to blacklist (mention or ID).",
        reason="Why they are blocked (optional, shown to them when denied).",
    )
    @_only_bot_owner()
    async def blacklist_add(
        self, interaction: discord.Interaction, user: discord.User, reason: str | None = None
    ) -> None:
        store = get_store()
        if store.is_blacklisted(user.id):
            # Idempotent no-op with a clear message beats silently "succeeding" twice.
            await interaction.response.send_message(
                f"⚠️ {user} is already on the blacklist.", ephemeral=True
            )
            return

        clean_reason = (reason or "").strip() or None
        store.add_to_blacklist(str(user.name), user.id, clean_reason)
        logger.info("Blacklisted %s (%s) by owner; reason=%r", user, user.id, clean_reason)
        suffix = f"\nReason: {clean_reason}" if clean_reason else ""
        await interaction.response.send_message(
            f"🚫 Blacklisted **{user}** (`{user.id}`).{suffix}", ephemeral=True
        )

    @app_commands.command(name="blacklist_remove", description="Remove a user from the blacklist.")
    @app_commands.describe(user="Who to unblock (mention or ID).")
    @_only_bot_owner()
    async def blacklist_remove(self, interaction: discord.Interaction, user: discord.User) -> None:
        store = get_store()
        # Capture the reason BEFORE removal so the confirmation can quote what they did.
        previous_reason = store.get_reason(user.id)

        if not store.remove_from_blacklist(user.id):
            await interaction.response.send_message(f"⚠️ {user} is not on the blacklist.", ephemeral=True)
            return

        logger.info("Unblacklisted %s (%s); had reason=%r", user, user.id, previous_reason)
        suffix = f"\nReason they had: {previous_reason}" if previous_reason else ""
        await interaction.response.send_message(
            f"✅ Removed **{user}** (`{user.id}`) from the blacklist.{suffix}", ephemeral=True
        )

    @app_commands.command(name="blacklist_list", description="List every blacklisted user (paginated).")
    @app_commands.describe(page="Page number to view (default 1).")
    @_only_bot_owner()
    async def blacklist_list(self, interaction: discord.Interaction, page: int = 1) -> None:
        entries = get_store().load().blacklist

        if not entries:
            await interaction.response.send_message("✅ The blacklist is empty.", ephemeral=True)
            return

        total_pages = (len(entries) + _ENTRIES_PER_PAGE - 1) // _ENTRIES_PER_PAGE
        # Clamp instead of erroring so a typo'd page number just shows the nearest valid one.
        page = max(1, min(page, total_pages))
        start = (page - 1) * _ENTRIES_PER_PAGE
        chunk = entries[start : start + _ENTRIES_PER_PAGE]

        lines = [self._format_entry(start + i + 1, e.uid, e.reason) for i, e in enumerate(chunk)]
        noun = "entry" if len(entries) == 1 else "entries"
        header = f"🚫 Blacklist — page {page}/{total_pages} ({len(entries)} {noun}):"
        await interaction.response.send_message(header + "\n" + "\n".join(lines), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    """Cog entry point — main.py's discover_cogs() calls this on load."""
    await bot.add_cog(BlacklistCog(bot))