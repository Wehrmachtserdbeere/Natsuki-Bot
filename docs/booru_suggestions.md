# Booru Cog — All Four Boards, Optimized

All boards KEPT per decision #4; each gets its own slash command in one `cogs/booru.py`, sharing utilities.

## Shared infrastructure (new)
- **Fetch utility:** one async function handling request building, retries (2x with backoff), JSON parsing and empty-result handling. Boards differ only by base URL + tag param names — no per-board duplicated logic.
- **Tag sanitizer:** replace the old per-board manual string hacks with a small allowlist/escape helper so tags are safe regardless of board quirks. Never build raw query strings from user input without escaping.
- **NSFW gate decorator (single source of truth):** `@nsfw_channel` checks `interaction.channel.is_nsfw()`; one place defines "adult content allowed", applied to every booru command including rule34xxx/bleachbooru. No per-command if-statements.

## `safebooru`  [REWRITE]
Keep: random/post search with tags. Changes: use shared fetch utility, sane default limit (e.g. 10), pagination via page param, error embed on API failure instead of silent print. All ages allowed due to safe nature of the board.

## `gelbooru`  [REWRITE]
Same treatment; gelbooru's XML/API differences absorbed inside the shared utility so the command body stays tiny. Age gated.

## `rule34xxx`  [REWRITE]
Keep behavior (explicitly adult), but gate strictly behind @nsfw_channel — never allow it in non-NSFW channels even if someone tries to bypass. Sanitize tags like the others; validate limits.

## `bleachbooru`  [REWRITE]
Same pattern; confirm endpoint still alive during Phase 7 and document fallback behavior if the board is unreachable.

## Card embed command (image posting)  [REWRITE]
Old: fetched booru post and built a rich card embed inline with lots of duplication against the search commands.
Proposal: one `post_card` helper reused by all four boards; build the embed from parsed API data directly (title, artist, source URL, preview thumbnail), no scraping of HTML pages.

## Rate limiting & abuse  [ADD]
Per-user cooldown on booru searches across the cog to protect both users and upstream APIs. True Natsukians receive a much higher rate limit because they're the bot hosts and more likely to be trustworthy not to abuse it.

# Existing Bugs [DEV-SUBMITTED]
In the v2 implementation, boorus can currently error with "AttributeError: 'NoneTye' object has no attribute 'find_all'" and similar if no post is found.