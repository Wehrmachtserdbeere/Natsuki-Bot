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
- [ ] `cogs/core.py`: ping, cute, about_me, bug_report (see core_suggestions.md)
- [ ] Config-driven presence rotation + clean startup sequence

## Phase 2 — Data & permissions layer
- [ ] Blacklist store migrated from longterm_lists.json (one-time forward migration script)
- [ ] `utils/checks.py`: @not_blacklisted, @true_natsuki, @nsfw_channel decorators
- [ ] `cogs/blacklist.py`: blacklist_add/remove/list with True Natsukian gate

## Phase 3 — Fun cogs
- [ ] oracle/oracle_ger shared prompt builder + input validation
- [ ] draw (URL fetch w/ timeout), roll (clamped params)
- [ ] neet_ai moved to fun cog with rate limiting

## Phase 4 — Media & conversion
- [ ] `cogs/convertor.py`: WEBM/MOV -> MP4 under 9.5 MB, bitrate from ffprobe duration (see webm_converter_suggestions.md)
- [ ] All subprocess work via asyncio.create_subprocess_exec

## Phase 5 — Music cog
- [ ] /music slash group per approved proposal
- [ ] Per-guild queue state, yt-dlp streaming, cleanup after every track

## Phase 6 — Links & moderation listeners
- [ ] `cogs/links.py`: config-driven rewrites + admin /links add/remove/list
- [ ] Reaction auto-delete logic ported into its own listener module

## Phase 7 — Booru cogs (optimized)
- [ ] Shared async fetch/sanitize utility, one NSFW-gate decorator for all four boards
- [ ] Card embed command rewrite

## Phase 8 — Polish & verification
- [ ] Testing cog (embedtest/test_error, owner-only), final code pass
- [ ] Cross-platform smoke test on Windows + Termux; secrets audit
- [ ] Mark ROADMAP done; tag v3.0.0