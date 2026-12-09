# NatsukiBot v3 — Project Brief

## Goal
Rewrite the legacy single-file bot (`F:\PyCharm Projects\NatsukiBot\bot.py`, ~2,940 lines)
into a clean, modular, cross-platform Discord bot (Windows 11 + Termux).
Stack: Python 3.14.2 · discord.py 2.7.1 · ffmpeg 8.0.1 · yt-dlp.

## Architecture
```
main.py            # entry point: Bot setup, minimal intents, cog loading, logging init
cogs/              # one feature per file, loaded via await bot.load_extension()
    core.py        # ping/cute/about_me, startup & presence management
    fun.py         # oracle/oracle_ger/draw/roll/neet_ai
    booru.py       # safebooru/gelbooru/rule34xxx/bleachbooru + card embeds
    music.py       # /music slash group (see docs/music_section.md)
    links.py       # config-driven URL rewriting + admin link management
    webm.py        # WEBM/MOV -> MP4 conversion under 9.5 MB
    blacklist.py   # True Natsukian gate + blacklist add/remove/list
    testing.py     # dev-only: embedtest, test_error (owner-gated)
utils/             # json_store.py (atomic+cached JSON), checks.py (@not_blacklisted,
                   # @true_natsuki, @nsfw_channel), media.py (ffprobe helpers)
config/            # link_mappings.json, settings.yaml — all paths & secrets via .env
```

## Global decisions log (from user review 2026-12-09)
| # | Topic | Decision |
|---|-------|----------|
| 1 | Interface | Slash commands only. No prefix support. |
| 2 | Music | Full rewrite, proposals in `docs/music_section.md`. |
| 3 | Local media | ALL removed (`img`, `shdf`, `fate`, `tanya`, `tomboy`, `rem`, `klk`, `rmeme`, `christ_chan`, `chan`, `megu`, all RR variants). Booru cogs replace them. |
| 4 | Boards | All four kept, optimized, NSFW-gated via reusable decorator. |
| 5 | Edgy content | `doompilled` removed. Twitter embedder config + commands rewritten neutrally. |
| 6 | Blacklist | Migrated to cached atomic JSON store; decorator-based checks; add/remove stays True Natsukian-only. |
| 7 | Link rewriting | Own cog, config-driven mappings, admin-gated `/links` management commands. |
| 8 | Extras | `neet_ai` → fun cog (fake AI with hardcoded responses). `embedtest`/`test_error` → owner-gated testing cog. `waifugame_id_grabber` removed for now. Startup/presence redesigned (see core_suggestions.md). |

## Global removal list
- Local media commands + RR variants (hard-coded Linux paths, replaced by booru cogs)
- `doompilled` (removed outright)
- `waifugame_id_grabber` (removed outright)
- All prefix-command plumbing and duplicate `sync` logic

## Requirements (corrected)
`discord.py==2.7.1`, `yt-dlp`, `aiohttp`, `beautifulsoup4`, `python-dotenv`, `defusedxml`,
`PyNaCl`, `mutagen`. Stdlib modules (`asyncio`, `json`, `pathlib`...) are NOT pip packages and
must never be listed in requirements.txt (the old file did). Secrets live in `.env`, gitignored.

## Detail documents
- `docs/DEV_TASKS.md` — supplementary tasks that are to be done first, unless explicitly specified otherwise
- `docs/ROADMAP.md` — phase plan & status
- `docs/music_section.md` — music overhaul proposals (user has annotated)
- `docs/core_suggestions.md` · `fun_suggestions.md` · `booru_suggestions.md`
- `docs/link_rewriting_suggestions.md` · `data_layer_suggestions.md`
- `docs/webm_converter_suggestions.md`