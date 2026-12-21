"""Long-term list storage: blacklist / whitelist / true Natsukians (ROADMAP Phase 2).

Why this module exists: the legacy bot kept ``longterm_lists.json`` at the repo root and
mixed int/str IDs inside it, so membership checks sometimes compared a dict against an int
and silently failed. This module is the single, typed replacement:

- One versioned JSON file (``config/longterm_lists.json``, next to presence.json) holding
  every long-term list, read/written ONLY through Phase 0's ``JsonStore`` (atomic save +
  in-process cache — never raw open()/json.dump()).
- Small predicates the checks decorators and management commands build on
  (``is_blacklisted``, ``get_reason``, ``add_to_blacklist``, ...).
- A module-level singleton so every consumer shares one cached copy; tests can point it at
  a temporary file via ``set_store_path()`` instead of mocking anything.

Corrupt or missing files degrade to safe defaults plus a warning — the bot must never
crash on bad data (same philosophy as Phase 1's presence config).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from utils.json_store import JsonStore
from utils.owner import get_owner_id

logger = logging.getLogger("natsuki.utils.lists_store")

# Bump only when the on-disk shape changes; future phases can then migrate old files.
SCHEMA_VERSION = 1
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config" / "longterm_lists.json"


def _coerce_id(value: Any) -> int | None:
    """Turn a raw JSON value into an int user ID, or return None if it can't be.

    The legacy file mixed ints with strings ("123456"), and Discord IDs are always
    64-bit integers — so anything that isn't an integer-shaped string is rejected
    rather than guessed at (garbage in the old bot silently became garbage checks).
    """
    if isinstance(value, bool):  # bool is a subclass of int; explicitly reject it.
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None



@dataclass(frozen=True)
class BlacklistEntry:
    """One blacklisted user. Kept as a dict-shaped {uid, reason} on disk so the
    migration from the legacy file is 1:1 (legacy stored exactly this shape)."""

    uid: int
    username: str = ""
    reason: str = ""


@dataclass(frozen=True)
class LongTermLists:
    """The whole longterm_lists.json file, typed. All IDs are ints — mixed str/int
    data from the legacy bot is normalised to int on load."""

    schema_version: int = SCHEMA_VERSION
    true_natsukians: tuple[int, ...] = ()
    blacklist: tuple[BlacklistEntry, ...] = field(default_factory=tuple)
    whitelist: tuple[int, ...] = ()




def _parse_lists(raw: Any) -> LongTermLists:
    """Convert raw parsed JSON into a validated LongTermLists.

    Anything malformed is skipped with a warning instead of raising — the legacy file was
    known to contain junk entries, and losing one bad row must never cost us the whole list.
    """
    if not isinstance(raw, dict):
        logger.warning("longterm_lists.json: expected a JSON object at top level; using defaults.")
        return LongTermLists()

    # Normalise true_natsukians / whitelist (plain ID lists in every known format).
    def parse_ids(key: str) -> tuple[int, ...]:
        values = raw.get(key, [])
        if not isinstance(values, list):
            logger.warning("longterm_lists.json: '%s' is not a list; ignoring it.", key)
            return ()
        ids: list[int] = []
        for item in values:
            uid = _coerce_id(item)
            if uid is None:
                logger.warning("longterm_lists.json: skipping malformed ID %r in '%s'.", item, key)
            else:
                ids.append(uid)
        return tuple(dict.fromkeys(ids))  # de-dupe while preserving order

    true_natsukians = parse_ids("true_natsukians")
    whitelist = parse_ids("whitelist")

    blacklist_raw = raw.get("blacklist", [])
    if not isinstance(blacklist_raw, list):
        logger.warning("longterm_lists.json: 'blacklist' is not a list; ignoring it.")
        blacklist_raw = []

    entries: list[BlacklistEntry] = []
    seen_uids: set[int] = set()
    for item in blacklist_raw:
        # Legacy shape is always a dict: {"uid": int|str, "reason": str} — the old bot
        # only ever wrote that form (see the real longterm_lists.json). Anything else
        # here is junk and gets skipped; plain ints ARE still fine for true_natsukians
        # / whitelist above, they just aren't valid blacklist rows.
        if not isinstance(item, dict):
            logger.warning("longterm_lists.json: skipping malformed blacklist entry %r.", item)
            continue
        username = str(item.get("username", "") or "").strip()
        uid = _coerce_id(item.get("uid", ""))
        reason = str(item.get("reason", "") or "").strip()
        if uid is None or uid in seen_uids:
            logger.warning("longterm_lists.json: skipping malformed/duplicate blacklist entry %r.", item)
            continue
        seen_uids.add(uid)
        entries.append(BlacklistEntry(username=username, uid=uid, reason=reason))

    return LongTermLists(true_natsukians=true_natsukians, blacklist=tuple(entries), whitelist=whitelist)


def _to_json(data: LongTermLists) -> dict[str, Any]:
    """Inverse of _parse_lists: the exact on-disk shape from PHASE_2_PLAN.md §2."""
    return {
        "schema_version": data.schema_version,
        "true_natsukians": list(data.true_natsukians),
        "blacklist": [{"username": e.username, "uid": e.uid, "reason": e.reason} for e in data.blacklist],
        "whitelist": list(data.whitelist),
    }


class ListsStore:
    """Cached wrapper around config/longterm_lists.json with the predicates used by
    checks.py and cogs/blacklist.py."""

    def __init__(self, path: str | Path = DEFAULT_PATH) -> None:
        self._store = JsonStore(path, _to_json(LongTermLists()))
        self.path = Path(path)

    def load(self) -> LongTermLists:
        """Return the current lists (cached by JsonStore after first read)."""
        return _parse_lists(self._store.load())

    def save(self, data: LongTermLists) -> None:
        """Persist *data* atomically (JsonStore guarantees no half-written file)."""
        self._store.save(_to_json(data))

    # --- Predicates & mutators -------------------------------------------------
    # Every method below follows the same pattern: load current lists, apply one
    # small change with ``dataclasses.replace`` (frozen dataclass → explicit copy),
    # save. Mutations return a bool telling the caller whether anything changed, so
    # commands can reply "already listed" / "not on the list" instead of guessing.

    def is_blacklisted(self, user_id: int) -> bool:
        """True when *user_id* appears on the blacklist."""
        return any(e.uid == user_id for e in self.load().blacklist)

    def get_reason(self, user_id: int) -> str | None:
        """Blacklist reason for *user_id*; None when not blacklisted or has no reason."""
        for entry in self.load().blacklist:
            if entry.uid == user_id:
                return entry.reason or None
        return None

    def add_to_blacklist(self, username: str, user_id: int, reason: str = "") -> bool:
        """Add *user_id*; returns False (no-op) when already present.

        This replaces the legacy duplicate-append bug where a dict was compared against an
        int and never matched, so repeated /blacklist_add calls appended duplicates.
        """
        data = self.load()
        if any(e.uid == user_id for e in data.blacklist):
            return False
        new_entry = BlacklistEntry(username=username, uid=user_id, reason=reason.strip())
        self.save(replace(data, blacklist=data.blacklist + (new_entry,)))
        logger.info("Blacklisted %d (%s).", user_id, reason or "no reason given")
        return True

    def remove_from_blacklist(self, user_id: int) -> bool:
        """Remove *user_id*; returns False when they weren't on the list."""
        data = self.load()
        if not any(e.uid == user_id for e in data.blacklist):
            return False
        remaining = tuple(e for e in data.blacklist if e.uid != user_id)
        self.save(replace(data, blacklist=remaining))
        logger.info("Removed %d from the blacklist.", user_id)
        return True

    def is_true_natsukian(self, user_id: int) -> bool:
        """Approved §4 definition: the configured owner OR a listed true Natsukian.

        get_owner_id() returns None when BOT_OWNER_ID is unset; that simply falls back to
        "listed IDs only" so the bot still boots (PHASE_2_PLAN.md §3.3).
        """
        data = self.load()
        owner_id = get_owner_id()
        return user_id == owner_id or user_id in data.true_natsukians

    def is_whitelisted(self, user_id: int) -> bool:
        """Whitelist membership (data only this phase — enforcement comes later, §8)."""
        return user_id in self.load().whitelist


# --- Module-level singleton ---------------------------------------------------------
# One shared ListsStore for the whole process. set_store_path() exists so unit tests can
# point the app at a throwaway temp file without touching production config.

_store: ListsStore | None = None


def get_store(path: str | Path | None = None) -> ListsStore:
    """Return the shared store, creating it on first use (lazy — keeps import cheap)."""
    global _store
    if _store is None or path is not None:
        _store = ListsStore(path if path is not None else DEFAULT_PATH)
    return _store


def set_store_path(path: str | Path) -> None:
    """Replace the singleton with a store for *path* (used by tests; call once at setup)."""
    global _store
    _store = ListsStore(path)

