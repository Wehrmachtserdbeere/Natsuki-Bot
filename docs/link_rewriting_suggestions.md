# Link Rewriting Cog — Config-Driven Overhaul

Old behavior (for reference): giant regex over every message, hard-coded replacement dict with a per-guild Twitter domain chosen from `twitter_embedder_settings.json` (keyed by the first valid domain in file order), plus webm conversion triggered inline in on_message.

## New design: `cogs/links.py`
- **Mappings file** `config/link_mappings.json`, structure:
  ```json
  {
    "services": { "twitter": ["vxtwitter.com", "fxtwitter.com"] },
    "redirects": { "pixiv.net": "phixiv.net", "youtu.be": "youtube.com/watch?v=" }
  }
  ```
  Service names are neutral and descriptive; no hardcoded guild ID lists baked into code.
- **Per-guild override:** optional `guild_overrides` section mapping guild id -> preferred service domain (replaces the old JSON's implicit first-key-is-default hack).
- Rewriting happens in an on_message listener but reuses cached config (read once at startup; see data_layer_suggestions.md) — no file I/O per message.

## Admin commands (NEW)  [ADD]
- `/links add <service> <domain>` — e.g. adds `vxtwitter.com` to the `twitter` service list. Requires guild owner/admin permission check (`@commands.has_permissions(administrator=True)` or a configurable role).
- `/links remove <service> <domain>` — removes an entry, with confirmation embed and validation that at least one domain remains per service (refuse to leave a service empty without explicit `--force`).
- `/links list` — shows current mappings for review.
All writes go through the atomic JSON store so concurrent edits can't corrupt the file; every change logged with who/when.

## Removals & cleanups  [REMOVE]
- Dead alternatives kept only as comments in old code (vxtiktok, instagramez, redditez) stay out of v3 unless re-added via config later — they're just data entries now, not code.
- The inline webm conversion in the message listener moves to its own cog/listener with clear separation of concerns (see webm_converter_suggestions.md).