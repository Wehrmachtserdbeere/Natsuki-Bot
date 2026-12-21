"""Single source of truth for the bot owner's Discord ID (ROADMAP Phase 2).

Why a tiny module: several gates need "is this user the dev?" — the True Natsukian
check in ``lists_store``, future admin commands, and anything that DMs bug reports.
Reading ``BOT_OWNER_ID`` from the environment here, once, keeps that logic in one
place instead of scattered ``os.environ`` calls (and the value is normalised to an
int so comparisons never mix types).

Behaviour when the variable is missing or malformed: log a warning and fall back to
"listed True Natsukians only", exactly as PHASE_2_PLAN.md §3.3 specifies — the bot
must still boot and stay usable, just without the owner shortcut.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger("natsuki.utils.owner")


def get_owner_id() -> int | None:
    """Return the configured owner ID as an int, or None when unset/invalid."""
    raw = os.environ.get("BOT_OWNER_ID", "").strip()
    if not raw:
        logger.warning(
            "BOT_OWNER_ID is not set in .env; True Natsukian management commands will "
            "only accept IDs from the migrated true_natsukians list."
        )
        return None

    try:
        owner_id = int(raw)
    except ValueError:
        logger.warning("BOT_OWNER_ID=%r is not a valid Discord ID; ignoring it.", raw)
        return None

    return owner_id