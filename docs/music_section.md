# Music Cog — Overhaul Proposals (FOR USER ANNOTATION)

Please mark each proposal **KEEP / CHANGE / REMOVE** inline. Old behavior is noted for reference.

## 1. Command structure: `/music` slash group  [ ] KEEP? [X] CHANGE? [ ] REMOVE?
Old: flat commands `play`, `queue`, `skip`, `remove`, `stop`, `disconnect`.
Proposal: one `/music` group with subcommands below — cleaner command list, single place for voice checks.
Dev-Decision: keep commands as `/play`, `/queue`, `remove`, `stop`, and `disconnect`, because users are used to this way instead of using nested `/play <command> <link/index>` commands.

## 2. `/play <query>`  [ ] KEEP? [X] CHANGE? [ ] REMOVE?
Old: free text OR URL via yt-dlp search, blocking-ish flow inside interaction.
Proposal: async resolve + "Searching..." ephemeral followup; validate empty/invalid query with a friendly reply (never crash).
Dev-Decision: Proposal accepted. Timeout should separate "loading content" versus "no content".

## 3. `/queue`  [ ] KEEP? [X] CHANGE? [ ] REMOVE?
Old: paginated View listing current track + upcoming, buttons for next page.
Proposal: keep pagination UI but build on discord.py's `discord.ui.PaginationView`; show play duration and who queued each item (old code did not).
Dev-Decision: Approved.

## 4. `/skip`  [ ] KEEP? [X] CHANGE? [ ] REMOVE?
Old: skips current track, stops if queue empties.
Proposal: keep; additionally require the requester to be a voice member in the same channel or have DJ-ish permission — your call on how strict.
Dev-Decision: Approved, requirements are being in the same voice chat.

## 5. `/stop` vs `/disconnect`  [ ] KEEP BOTH? [X] MERGE? [X] REMOVE ONE?
Old: both exist with overlapping behavior (stop = clear queue + leave; disconnect = kick only).
Proposal: keep `stop` (clears queue, leaves) and drop `disconnect`, or merge into one. Decide here.
Dev-Decision: Approved. Merge into `/stop`.

## 6. `/loop <off|track|queue>` — NEW?  [X] ADD? [ ] SKIP?
Not in old bot. Cheap to add with the new per-guild state object; useful for streaming sessions.
Dev-Decision: Very good idea. Approved.

## 7. Queue persistence between restarts  [ ] KEEP IN-MEMORY ONLY? [X] PERSIST TO JSON (HYBRID)?
Old: in-memory defaultdict (lost on restart).
Proposal: in-memory by default, optional `queue.json` if you want survival across restarts.
Dev-Decision: Memory is the source of truth; atomic JSON snapshot for crash/restart recovery. Per-guild GuildPlayer with lock + single loop task to prevent the mixing bug. Metadata only, never stream URLs. Handlers: alone-in-VC grace period (60s) + queue TTL (10 min), (admin) /shutdown clear:true or --clear-queue flag, corrupt file -> .bak + start empty, version field, 100-track cap.

## 8. Audio pipeline internals  [ ] KEEP? [X] KEEP GOALS, CHANGE MECHANISM?
Proposal (implementation detail, low user impact): replace old FFmpegPCMAudio source juggling with a single
async generator feeding yt-dlp's audio stream into ffmpeg via `discord.FFmpegAudio`; guarantees cleanup after every track so no zombie processes remain on Windows/Termux.
Dev-Decision: Do not use async-generator/stdin piping or subclass discord.FFmpegAudio. Use yt-dlp in an executor, resolve stream URL just before playback, FFmpegPCMAudio/FFmpegOpusAudio with reconnect options, try/finally + source.cleanup() on every path (skip, stop, error, disconnect, shutdown). Verify no leftover ffmpeg processes after 20 skips on Windows and Termux.

## 9. Volume control `/music volume <0-150>` — NEW?  [ ] ADD? [X] SKIP?
Optional convenience for voice channels; old bot had none.
Dev-Decision: Skip.

## Notes section (free-form)
Write anything else here and I'll fold it into the plan before Phase 5 begins.
Dev-1: Add timeout to clear the queue and leave when alone in a voice chat for more than a timeout time; old implementation did not work.
Dev-2: (IMPORTANT): yt-dlp has to be updated regularly, either inform the users about this, or add a toggle into the settings file that allows automatic self-updates of yt-dlp to the latest stable version on regular intervals (~once a day) (opt-in).