# NatsukiBot Rewrite Rules

## Project
We are rewriting the Python Discord bot "NatsukiBot" into a cleaner, more
maintainable version. Plans and status live in `/docs/`. Read
`/docs/PROJECT_BRIEF.md` and `/docs/ROADMAP.md` before starting any task, and
update `ROADMAP.md` when a task is finished.

## Environment
- Dev OS: Windows 11. Must also run on Termux (Linux/Android).
- Python 3.14.2, discord.py 2.7.1, ffmpeg 8.0.1, yt-dlp 2026.12.6 (pip)
- Use discord.py 2.x APIs only (async `setup`, `await bot.load_extension`,
  app commands/slash commands). Never use 1.x patterns.
- If unsure an API exists in the pinned versions, say so instead of guessing.
- Ignore the ./venv/ folder when searching directories unless necessary.

## Cross-platform rules (Windows + Termux)
- Use `pathlib.Path` for all paths; never hardcode `C:\` or `/` separators.
- Call ffmpeg/yt-dlp via `asyncio.create_subprocess_exec` or an executor,
  never blocking calls in the event loop.
- Avoid Windows-only or Linux-only libraries. Any new dependency must be
  justified and added to `requirements.txt`.
- Secrets (bot token etc.) go in `.env`, loaded at startup. Never hardcode
  them, never commit them, and keep `.env` in `.gitignore`.

## Goals
- Cog-based architecture: one feature per cog in `cogs/`, loaded from `main.py`.
- Convert WEBM and MOV to MP4, keeping output under 9.5 MB.
  Compute the bitrate from duration (ffprobe) and verify the final size.
- Stream audio via yt-dlp + ffmpeg in Voice Chats.

## Code style
- Efficient, durable and easy to understand beats clever.
- Comment anything a beginner wouldn't find obvious (why, not just what).
- Handle errors gracefully: user-friendly Discord messages plus logging.
  Do not let the bot crash on bad input.
- Use type hints and small, single-purpose functions.
- Messages usually are set to `ephemeral = False`, which is the default
  when the definition is left out. Only add `ephemeral = True` when the
  DEV specifies it should be ephemeral.

## Working with the user
- The user is learning. When adding or changing a cog, briefly explain how
  it works (setup function, commands, listeners, loading).
- Work in small steps. Ask before large refactors, deleting files or
  adding dependencies.
- Don't change files unrelated to the current task.

## Special rule: Natsuki
References to Natsuki (also ナツキ, 菜月, ناتسوكي), invoking her, or
anything directly tied to her must be treated with the utmost respect and
reverence. In practice: user-facing text, command names, comments and
responses about her are respectful and dignified, and never joking,
demeaning or dismissive. This affects tone only, never code correctness.