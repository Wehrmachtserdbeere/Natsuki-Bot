# Phase 2 Plan — Blacklist & Permissions

Status: PLAN (not yet implemented). Source of truth for scope: `ROADMAP.md` Phase 2.
Decisions in this doc were made with the dev on 12/20/2026 and should be treated as approved.

## 1. Goal

Turn the legacy blacklist system into a small, safe, reusable foundation:

- A single JSON-backed store for long-term lists (blacklist, whitelist, true Natsukians).
- Decorator-based checks (`utils/checks.py`) that gate commands behind those lists.
- Management slash commands so the dev can add/remove/list entries without touching files.
- A forward-migration script that imports the old `longterm_lists.json` data verbatim.

Out of scope for Phase 2 (explicitly deferred, see §8): whitelist enforcement, gist sync,
per-user rate limiting, and blanket-decorating every existing command.

## 2. Where the data lives

New file: `config/longterm_lists.json` (same folder as `config/presence.json`, consistent with
the "config-driven" pattern from Phase 1). The legacy project kept this at the repo root; we do
not copy it there — the migration script reads from wherever the dev points it.

Schema (versioned so future phases can change shape safely):

```json
{
  "schema_version": 1,
  "true_natsukians": [883054741263888384],
  "blacklist": [{"uid": 123456789012345678, "reason": "spam"}],
  "whitelist": []
}
```

Notes:
- IDs are stored as **integers** everywhere (the legacy code mixed int/str; we normalise).
- `blacklist` entries keep the legacy `{uid, reason}` shape so old data migrates 1:1.
- All reads/writes go through the existing `utils/json_store.py` `JsonStore` (atomic write +
  in-process cache), never raw `open()`/`json.dump()`.

## 3. New modules

### 3.1 `utils/lists_store.py`
A thin typed wrapper over `JsonStore`, one instance per list concept:

- `LongTermLists` dataclass mirroring the schema above (typed, with defaults).
- `load()` / `save()` helpers; corrupt or missing file → safe defaults + a warning log
  (same philosophy as Phase 1's presence config: never crash on bad input).
- Convenience predicates used by checks and commands:
  - `is_blacklisted(user_id) -> bool`
  - `get_reason(user_id) -> str | None`
  - `add_to_blacklist(user_id, reason)` (no-op + return False if already present — fixes the
    legacy duplicate-append bug where a dict was compared against an int)
  - `remove_from_blacklist(user_id) -> bool`
  - `is_true_natsukian(user_id) -> bool` (owner OR listed ID; see §4)

### 3.2 `utils/checks.py`
Two decorators, both usable on app-command functions inside a cog:

- `@not_blacklisted` — blocks blacklisted users with a friendly reply ("You are not allowed to
  use this command." + reason if provided), logs the attempt.
- `@true_natsuki_only` — allows only owner/True Natsukians; everyone else gets a polite denial.
  Used on management commands and future admin features.

Implementation detail: discord.py 2.x app-command decorators wrap the function, so these are
plain `functools.wraps` wrappers that run the guard *before* calling through — no interaction
parsing tricks needed. The store singleton is read lazily inside the wrapper so tests can swap it.

### 3.3 `utils/owner.py` (tiny)
Resolves `BOT_OWNER_ID` from env once and exposes `get_owner_id() -> int | None`. Missing owner
ID → warning log + gate falls back to "listed true Natsukians only" so the bot still boots.

### 3.4 `scripts/migrate_longterm_lists.py`
Standalone, runnable with plain Python (no bot import required):

```
python scripts/migrate_longterm_lists.py --source "<path-to-legacy-longterm_lists.json>" [--dest config/longterm_lists.json] [--dry-run]
```
Behaviour (legacy formats verified against old-project source, `bot.py` L276–L309 / L2618–L2658):

Confirmed legacy shapes:
- **blacklist** → list of objects `{"uid": int, "reason": str}` (`check_user_in_blacklist` reads `entry['uid']`/`entry['reason']`; add-command appends that dict shape).
- **true_natsukians** → plain ID list; legacy compared IDs as strings → normalise to ints.
- **whitelist** → *plain* ID list in legacy code (`user_id in whitelist`, L2628/L2633), not objects. Wrap any entries into `{"uid": …, "reason": ""}` (currently empty — no-op today, handled for robustness).

Steps:
1. Read the legacy JSON; validate it is an object containing the three expected keys (missing key → clear error message). Tolerate mixed str/int IDs (normalise to int); skip malformed entries with a stderr warning instead of crashing.
2. Normalise each list per the rules above, logging every conversion to stdout.
3. Merge into the new schema with `schema_version: 1`; write atomically via a small local tempfile + `os.replace` helper (~10 lines) so the script stays standalone (no imports from bot/utils).
4. If the destination already exists, refuse to overwrite unless `--force` is passed (idempotent re-runs safe; data never silently destroyed).
5. Print exactly what was migrated and where it landed; exit non-zero on unreadable source or invalid JSON.

### 3.5 `cogs/blacklist.py`
New cog with three management commands, all gated by `@true_natsuki_only`:

- `/blacklist_add user:<member> reason:<text>` — adds or reports already-listed. Refuses to add the
  owner or the bot itself, and refuses whitelisted users while the whitelist is non-empty (both are
  legacy guards: old bot.py L2631–L2648).
- `/blacklist_remove user:<member>` — removes; friendly "not on the list" otherwise. Whitelisted
  users cannot be removed either (legacy L2746+).
- `/blacklist_list` — shows current blacklist (uid + reason), paginated if long, capped at a
  sane number per page to stay within Discord message limits.

Cog follows the Phase 1 pattern: module docstring beginner tour, `setup(bot)` at the bottom,
errors logged + user-friendly replies only.

## 4. The "True Natsukian" gate (approved decision)

Definition = **legacy parity**: a user is True Natsukian if
`user.id == BOT_OWNER_ID` (from `.env`) **OR** `user.id in true_natsukians` (migrated list).
No Discord-role logic, no gist sync. The whitelist exists as data only this phase and gains
meaning in a later phase (see §8).

## 5. Changes to existing files

- `main.py`: no behaviour change needed — cog auto-discovery already picks up `cogs/blacklist.py`.
  Only add store/owner initialisation if it proves cleaner inside `setup_hook()`; prefer lazy init
  inside the modules themselves so loading stays dumb.
- `.env.example`: document `BOT_OWNER_ID` (required for management commands).
- `docs/ROADMAP.md`: mark Phase 2 done when implemented (per project rules, update on completion).

## 6. Error handling & cross-platform

- All paths via `pathlib.Path`; no hardcoded separators; works unchanged on Termux.
- Missing/corrupt JSON → defaults + warning log, never a traceback.
- Discord API errors (unknown user, permission issues) caught and turned into friendly replies.
- No blocking I/O in the event loop beyond what `JsonStore` already does (sync-but-fast for small
  files; acceptable here — flag it if the store ever grows).

## 7. Validation plan

1. Unit-testable core: store predicates + migration normalisation get a small pytest file under
   `tests/` (pure functions, no Discord needed). Run with the repo venv before touching live bot.
2. Dry-run migration against the real legacy file first (`--dry-run`), eyeball counts.
3. Boot the bot locally: cog loads, `/blacklist_list` works, a blacklisted test account is blocked
   from `/ping`, owner can add/remove.
4. Confirm global command sync picks up the three new commands (remember ~1h propagation).

## 8. Explicitly deferred to later phases

- Whitelist enforcement semantics (what being whitelisted actually does).
- Gist backup/sync of long-term lists (legacy had it; not needed for Phase 2 scope).
- Applying `@not_blacklisted` retroactively to every existing command — we add checks where they
  matter as each phase touches a cog, rather than blanket-decorating in this phase.
- Rate limiting / per-user cooldowns (its own roadmap item).

## 9. Suggested order of work

1. `utils/lists_store.py` + tests → green.
2. Migration script + dry-run against the legacy file.
3. `utils/checks.py` + `utils/owner.py`.
4. `cogs/blacklist.py`, boot test, then mark Phase 2 complete in `ROADMAP.md`.