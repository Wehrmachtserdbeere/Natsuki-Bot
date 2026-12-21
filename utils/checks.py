"""Custom command checks for NatsukiBot.

Decorators that gate commands on the long-term lists managed by
``utils.lists_store`` (see docs/PHASE_2_PLAN.md §3.2):

* ``@not_blacklisted``  - blocks users listed in the global blacklist, and
  logs every blocked attempt for audit purposes.
* ``@true_natsuki_only`` - restricts a command to True Natsukians (the
  whitelist), with an exemption path while the list is non-empty.

Both decorators are usable on slash commands defined inside cogs; they wrap
discord.py's built-in ``app_commands.check`` so error handling, embeds and
help-text hiding all work exactly like standard checks.

Why not reuse cog checks?  The blacklist applies to slash commands (and any
future interaction), not just prefix messages, so the check must be built on
the discord.py app-command system rather than ``commands.CheckCogMixin``.
"""

from __future__ import annotations

import logging
from typing import Callable

import discord
from discord import app_commands

from utils.lists_store import get_store

logger = logging.getLogger("natsuki.checks")


def _audit_blocked(
    interaction: discord.Interaction,
    command_name: str,
    kind: str,
) -> None:
    """Log a blocked attempt for audit purposes (never crashes the caller)."""
    try:
        user = interaction.user or interaction.client.user  # type: ignore[assignment]
        guild = interaction.guild
        logger.info(
            "%s blocked '%s' on user=%s id=%s guild=%s",
            kind,
            command_name,
            getattr(user, "name", "?"),
            getattr(user, "id", "?"),
            guild.name if guild else "DM/unknown",
        )
    except Exception:  # noqa: BLE001 - audit logging must never raise.
        logger.exception("Failed to log blocked attempt for '%s'", command_name)


def not_blacklisted(
    *,
    message: str | None = None,
) -> Callable[[app_commands.CommandCallback], app_commands.Command]:
    """Block the invoking user when they are on the global blacklist.

    Args:
        message: Optional override for the failure text. By default a
            respectful apology is shown; when the store knows *why* the user
            was blacklisted, that reason is quoted in the reply too (it is
            stored by ``/blacklist_add`` and never edited afterwards).

    Usage::

        @app_commands.command(name="ping")
        @not_blacklisted()
        async def ping(interaction: discord.Interaction) -> None: ...
    """

    async def predicate(
        interaction: discord.Interaction,
        command_name: str | None = None,
    ) -> bool:
        store = get_store()
        if not store.is_blacklisted(interaction.user.id):
            return True

        # Default parameters are evaluated once at definition time, so the
        # command name must be resolved lazily from the interaction instead.
        name = command_name or getattr(interaction.command, "name", "?")
        _audit_blocked(interaction, name, "Blacklist")
        reason = store.get_reason(interaction.user.id)
        text = message or (
            "I'm sorry — I can't help with that. You are currently blacklisted."
            + (f" Reason: {reason}" if reason else "")
        )
        raise app_commands.MissingPermissions(text=text)

    return app_commands.check(predicate)


def true_natsuki_only(
    *,
    message: str | None = None,
) -> Callable[[app_commands.CommandCallback], app_commands.Command]:
    """Restrict a command to True Natsukians (the whitelist).

    While the whitelist is non-empty, members listed there are always allowed.
    Once it becomes empty again (e.g. after ``/blacklist_remove`` of every
    member), only the true-Natsukian list itself grants access — matching the
    legacy semantics: an empty whitelist means "no exemptions", not "everyone".

    Args:
        message: Optional override for the failure text.

    Usage::

        @app_commands.command(name="who")
        @true_natsuki_only()
        async def who(interaction: discord.Interaction) -> None: ...
    """

    async def predicate(
        interaction: discord.Interaction,
        command_name: str | None = None,
    ) -> bool:
        store = get_store()
        if store.is_true_natsukian(interaction.user.id):
            return True
        # While any member is explicitly whitelisted, they are always allowed.
        if store.is_whitelisted(interaction.user.id):
            return True

        name = command_name or getattr(interaction.command, "name", "?")
        _audit_blocked(interaction, name, "True Natsuki only")
        raise app_commands.MissingPermissions(
            message=message or "This command is reserved for true Natsukians.",
        )

    return app_commands.check(predicate)