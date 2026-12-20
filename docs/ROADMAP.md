# NatsukiBot v3 — Roadmap

Status legend: `[ ]` todo · `[~]` in progress · `[x]` done

## Phase 0 — Scaffolding
- [x] Project brief (`PROJECT_BRIEF.md`) and this roadmap created
- [x] Read over `/docs/` files following user edits (2026-12-09; music_section Dev-Decisions verified)
- [x] `main.py` skeleton: Bot class, minimal intents (guilds/message_content), logging init with RotatingFileHandler
- [x] `utils/json_store.py`: atomic write + in-memory cache layer
- [x] `.env.example`, corrected `requirements.txt` (discord.py[voice]==2.7.1, python-dotenv, yt-dlp only for now), `.gitignore` (+ `.clineignore`)

- [x] DEV: .env added with Bot Token included.

## Phase 1 — Core cog & startup/presence redesign
- [x] `cogs/core.py`: ping, cute, about_me, bug_report (see core_suggestions.md); owner-only `/sync` was removed 2026-12-09 in favour of global-only registration (2)
  - [x] Added `/version` command + cupcake-aware `/cute` (2026-12-09): version now sourced from single-source-of-truth `utils/version.py`; `/cute` replies with Natsuki's signature cupcake lines when the user mentions cupcakes, otherwise a random wholesome line
- [x] Config-driven presence rotation + clean startup sequence (`config/presence.json` created 2026-12-09; all three categories populated and validated)
- [x] Startup slash-command registration fix (2026-12-09): global `tree.sync()` in `setup_hook()` only — per-guild copy+sync removed on purpose so commands live globally; tradeoff is Discord's ~1h propagation after changes. Owner-ID vars documented in `.env.example`
  - [x] Follow-up (2026-12-09): purged 5 stale guild-scoped command copies left over from the old per-guild scheme (`_tmp_cleanup_guild_cmds.py`, run once; verified zero remain). Restart `main.py` to re-sync globals — expect up to ~1h before `/ping` etc. show in every server's "/" menu
- [x] Dev tasks in `/docs/DEV_TASKS.md` completed (2026-12-09):
  - [x] `/cute` reworked into tsundere denial ("I'm NOT cute!!!") — invoking it is equivalent to telling Natsuki she's cute; replies with a random line from the denial pool, never anything else
  - [x] `/about_bot`: embed (version from `utils/version.py`, author credit, Python/discord.py/yt-dlp/ffmpeg versions with freshness flags via short-timeout PyPI lookup), support server link from `.env` (`SUPPORT_SERVER_INVITE`)
    - [x] Final per user feedback (2026-12-09): author name read from settings — `BOT_AUTHOR` env var, default "Strawberry Mk.VI"; no stored baseline versions of any kind; each version line shows the installed value and appends only `(outdated)` when PyPI has a newer release or `(unknown)` when it can't be determined (ffmpeg: version string or `unknown`, never flagged since there is no registry check for it); added `aiohttp` to requirements for the lookups
  - [x] `/about_me`: added typo hint pointing to `/about_bot`
  - [x] DEV ONLY: Test newly implemented commands


## Phase 2 — Data & permissions layer
- [ ] Blacklist store migrated from longterm_lists.json (one-time forward migration script)
- [ ] `utils/checks.py`: @not_blacklisted, @true_natsuki, @nsfw_channel decorators
- [ ] `cogs/blacklist.py`: blacklist_add/remove/list with True Natsukian gate
- [ ] DEV ONLY: Test newly implemented commands

## Phase 3 — Fun cogs
- [ ] oracle/oracle_ger shared prompt builder + input validation
- [ ] draw (URL fetch w/ timeout), roll (clamped params)
- [ ] neet_ai moved to fun cog
- [ ] DEV ONLY: Test newly implemented commands

## Phase 4 — Media & conversion
- [ ] `cogs/convertor.py`: WEBM/MOV -> MP4 under 9.5 MB, bitrate from ffprobe duration (see webm_converter_suggestions.md)
- [ ] All subprocess work via asyncio.create_subprocess_exec
- [ ] DEV ONLY: Test newly implemented commands

## Phase 5 — Music cog
- [ ] /music slash group per approved proposal
- [ ] Per-guild queue state, yt-dlp streaming, cleanup after every track
- [ ] DEV ONLY: Test newly implemented commands

## Phase 6 — Links & moderation listeners
- [ ] `cogs/links.py`: config-driven rewrites + admin /links add/remove/list
- [ ] Reaction auto-delete logic ported into its own listener module
- [ ] DEV ONLY: Test newly implemented commands

## Phase 7 — Booru cogs (optimized)
- [ ] Shared async fetch/sanitize utility, one NSFW-gate decorator for all four boards
- [ ] Card embed command rewrite
- [ ] DEV ONLY: Test newly implemented commands

## Phase 8 — Polish & verification
- [ ] Testing cog (embedtest/test_error, owner-only), final code pass
- [ ] Cross-platform smoke test on Windows + Termux; secrets audit
- [ ] Mark ROADMAP done; tag v3.0.0