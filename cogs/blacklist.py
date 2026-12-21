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

from utils.lists_store import BlacklistEntry, get_store
from utils.owner import get_owner_id

logger = logging.getLogger(__name__)

# How many blacklist entries to show per page of /blacklist_list. Five keeps each embed
# scannable at a glance; longer lists are browsed with the ◀ Previous / Next ▶ buttons on
# the BlacklistPagesView below (no `page` argument — Discord components handle paging).
_ENTRIES_PER_PAGE = 5

# How long the pager buttons stay clickable. The library default is only 120 s, which is
# easy to blow past while reading a list; after this timeout Discord auto-disables the
# view and any late click fails (handled gracefully in _go_to).
_BUTTON_TIMEOUT_SECONDS = 300


def _only_bot_owner() -> app_commands.Check[discord.Interaction]:
    """Predicate factory: True only when the invoker is the configured bot owner."""

    async def predicate(interaction: discord.Interaction) -> bool:
        owner_id = get_owner_id()
        if owner_id is None or interaction.user.id != owner_id:
            # Friendly denial (same style as utils.checks.not_blacklisted): tell the user
            # plainly instead of leaving them wondering why nothing happened.
            await interaction.response.send_message(
                "Only the bot's DEV may manage the blacklist.", ephemeral=True
            )
            return False
        return True

    return app_commands.check(predicate)


def _format_entry(index: int, entry: BlacklistEntry) -> str:
    """One numbered line of the /blacklist_list embed description."""
    # username is stored but optional (legacy entries may not have one), so it only shows
    # up when present; <@uid> renders as a clickable user link inside embed descriptions.
    who = f"**{entry.username}** " if entry.username else ""
    return f"{index}. {who}<@{entry.uid}> — {entry.reason or '(no reason given)'}"


def _build_list_embed(entries: list[BlacklistEntry], page: int, total_pages: int) -> discord.Embed:
    """Build the red 🚫 embed showing one page of blacklist entries."""
    start = (page - 1) * _ENTRIES_PER_PAGE
    chunk = entries[start : start + _ENTRIES_PER_PAGE]
    lines = [_format_entry(start + i + 1, entry) for i, entry in enumerate(chunk)]

    noun = "entry" if len(entries) == 1 else "entries"
    return discord.Embed(
        title="Blacklist",
        description="\n".join(lines),
        color=discord.Color.red(),  # same red family as core.py's error/report embeds
    ).set_footer(text=f"Page {page}/{total_pages} · {len(entries)} {noun} total")


class BlacklistPagesView(discord.ui.View):
    """◀ / ▶ pager for the /blacklist_list embed.

    The entry list is snapshotted when the command runs, so paging stays consistent even
    if someone edits the blacklist mid-browse — a deliberate tradeoff over re-reading the
    store on every click (the cached store would make that cheap too, but then page 2 of a
    stale view could show entries nobody asked for).
    """

    def __init__(self, entries: list[BlacklistEntry]) -> None:
        super().__init__(timeout=_BUTTON_TIMEOUT_SECONDS)
        self._entries = entries  # snapshot at command time (deterministic pagination)
        self.page = 1
        # ceil division without math.ceil; max(1, ...) keeps "Page 1/1" sane for one page.
        self.total_pages = max(1, -(-len(entries) // _ENTRIES_PER_PAGE))
        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        """Disable whichever edge button would leave the valid page range."""
        self.previous_button.disabled = self.page <= 1
        self.next_button.disabled = self.page >= self.total_pages

    async def _go_to(self, interaction: discord.Interaction, new_page: int) -> None:
        # Clamp defensively even though buttons are disabled at both ends.
        self.page = max(1, min(new_page, self.total_pages))
        try:
            await interaction.response.edit_message(
                embed=_build_list_embed(self._entries, self.page, self.total_pages), view=self
            )
        except discord.HTTPException as exc:
            # Interaction expired (user clicked after the timeout) — nothing to fix, just log.
            logger.warning("Blacklist pager could not update the message: %s", exc)

    @discord.ui.button(label="◀ Previous", style=discord.ButtonStyle.secondary)
    async def previous_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._go_to(interaction, self.page - 1)

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.primary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._go_to(interaction, self.page + 1)


class BlacklistCog(commands.Cog):
    """Slash commands for managing config/longterm_lists.json's blacklist."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot  # kept for symmetry with other cogs; unused so far.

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
                f"{user} is already on the blacklist.", ephemeral=True
            )
            return

        clean_reason = (reason or "").strip() or None
        store.add_to_blacklist(str(user.name), user.id, clean_reason)
        logger.info("Blacklisted %s (%s) by owner; reason=%r", user, user.id, clean_reason)
        suffix = f"\nReason: {clean_reason}" if clean_reason else ""
        await interaction.response.send_message(
            f"Blacklisted **{user}** (`{user.id}`).{suffix}", ephemeral=True
        )

    @app_commands.command(name="blacklist_remove", description="Remove a user from the blacklist.")
    @app_commands.describe(user="Who to unblock (mention or ID).")
    @_only_bot_owner()
    async def blacklist_remove(self, interaction: discord.Interaction, user: discord.User) -> None:
        store = get_store()
        # Capture the reason BEFORE removal so the confirmation can quote what they did.
        previous_reason = store.get_reason(user.id)

        if not store.remove_from_blacklist(user.id):
            await interaction.response.send_message(f"{user} is not on the blacklist.", ephemeral=True)
            return

        logger.info("Unblacklisted %s (%s); had reason=%r", user, user.id, previous_reason)
        suffix = f"\nReason they had: {previous_reason}" if previous_reason else ""
        await interaction.response.send_message(
            f"Removed **{user}** (`{user.id}`) from the blacklist.{suffix}", ephemeral=True
        )

    @app_commands.command(name="blacklist_list", description="List every blacklisted user (paginated).")
    @_only_bot_owner()
    async def blacklist_list(self, interaction: discord.Interaction) -> None:
        entries = get_store().load().blacklist

        if not entries:
            await interaction.response.send_message(
                embed=discord.Embed(description="The blacklist is empty.", color=discord.Color.green()),
                ephemeral=True,
            )
            return

        # One page of 5 plus a ◀/▶ pager; the view keeps its own entry snapshot so paging
        # stays stable while the owner browses.
        view = BlacklistPagesView(entries)
        await interaction.response.send_message(
            embed=_build_list_embed(entries, view.page, view.total_pages), view=view, ephemeral=True
        )


async def setup(bot: commands.Bot) -> None:
    """Cog entry point — main.py's discover_cogs() calls this on load."""
    await bot.add_cog(BlacklistCog(bot))