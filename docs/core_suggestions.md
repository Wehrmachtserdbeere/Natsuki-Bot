# Core Cog — Command & Startup Overhaul

## `ping`  [REWRITE]
Old: printed latency via print(). Proposal: ephemeral reply "Pong! X ms" using bot.latency, plus API round-trip measured with a timeit around an actual REST call (e.g. fetching the guild) so it reflects real API health, not just websocket heartbeat lag.

## `cute`  [REWRITE]
Old: random cute image/quote from list. Proposal: keep behavior; move data into cogs/core.py constants or config file so edits don't touch code. Respectful, dignified tone toward Natsuki at all times (per project rules).

## `about_me`  [KEEP AS-IS WITH TOUCHES]
Old: static embed about the bot/author. Proposal: keep; read version string from a single __version__ constant and log which build is running at startup instead of relying on scattered prints.

## `bug_report`  [REWRITE]
Old: sent report to owner via DM/print pipeline, easy to fail silently.
Proposal: log the full traceback with context (user, guild, channel) through logging.exception(); reply user-friendly "Thanks — reported." Never expose internals to the reporter. Add a cooldown per user to prevent spam.

## `sync`  [REWRITE — single source of truth]
Old: two overlapping sync implementations plus gist code path disabled in production.
Proposal: one owner-only function that copies global app commands onto each guild (or vice versa), logs every action, and removes the dead gist integration entirely.

## Startup redesign  [REPLACE OLD FLOW]
Old on_ready: print() banner, ASCII Natsuki dump, latency loop every 30 s all tangled together; failures swallowed by bare excepts.
Proposal:
1. `main.py` sets up logging FIRST (RotatingFileHandler + console), then loads cogs in dependency order (utils/data before feature cogs). Each cog load is wrapped so one failure logs loudly and the rest still load — bot starts degraded instead of not at all.
2. ASCII banner moved into a startup log line or removed; no more print().
3. Latency "loop" replaced by an on-demand health command or a periodic task via discord.ext.tasks with configurable interval, logged at DEBUG.

## Presence redesign  [REPLACE OLD FLOW]
Old: random custom status rotation hack inside on_ready + voice state update juggling.
Proposal: config-driven presence file (status text list, change-interval seconds) applied once in setup_hook; if you want activity variety use `discord.ActivityType.listening/playing` set via a background task with graceful shutdown support. Voice-channel status auto-disconnect logic moves to the music cog where it belongs, not core.

## Testing commands  [MOVE]
`embedtest`, `test_error` move into `cogs/testing.py`, gated by owner-only check so they can never be invoked publicly.