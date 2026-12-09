# Data Layer & Permissions — Blacklist Overhaul

## Storage migration  [REWRITE]
Old: `longterm_lists.json` re-read from disk on every message/event check; writes done ad hoc.
Proposal:
- Keep the existing file format so current data carries over untouched, but load it once at startup into an in-memory store (`utils/json_store.py`).
- All mutations go through atomic write (write temp file -> os.replace) plus cache invalidation, so a crash mid-write can't corrupt the list.
- One-time forward migration script converts any legacy fields into the new schema and logs what changed; run it manually once during Phase 2.

## Decorator-based checks  [ADD — per decision #6]
Old: every relevant handler called `is_in_blacklist(...)` manually, scattered everywhere.
Proposal in `utils/checks.py`:
```python
def not_blacklisted(ctx):        # blocks a command entirely for blacklisted users
    ...
def true_natsuki_only(ctx):      # gates admin actions to the owner/True Natsukian role
    ...
```
Usage becomes declarative:
```python
@app.command(name="play")
@not_blacklisted()          # no manual if-check inside the function body
async def play(...): ...
```
- `blacklist_add` / `blacklist_remove` / `blacklist_list` stay gated behind True Natsukian only, using @true_natsuki_only.
- Blacklist state changes emit an audit log line (who added/removed whom, when) for traceability.

## Why this matters here  [RATIONALE]
The old code mixed storage reads, permission checks and command logic in one place; the decorator pattern removes ~every manual is_in_blacklist call site, centralizes policy, and makes it impossible to forget a check on a new command — new commands simply opt in by decorating.

## Secrets & config  [HARDENING]
Bot token and any API keys move to .env (gitignored); no hardcoded values anywhere; .env.example documents every required variable for setup.