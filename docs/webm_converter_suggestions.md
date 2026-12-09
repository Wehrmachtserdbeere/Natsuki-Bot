# WebM/MOV -> MP4 Conversion Cog (<= 9.5 MB)

Goal per project rules: convert WEBM and MOV attachments to MP4, keep output under the Discord free-tier limit of 9.5 MB by computing bitrate from duration, then verifying actual file size after encoding. Old code did this inline in on_message with blocking subprocess calls — fully replaced here.

## New design: `cogs/convertor.py`
- Own on_message video attachment listener instead of piggybacking on the message pipeline; separation keeps link rewriting and conversion independent.
- All ffprobe/ffmpeg invocations via asyncio.create_subprocess_exec — never blocking calls in the event loop (cross-platform rule: works identically on Windows paths and Termux/Linux).
- Temp dirs built with pathlib.Path + tempfile.mkdtemp, cleaned up deterministically after each conversion even on error.

## Bitrate computation  [CORE ALGORITHM]
1. Probe duration & stream info via ffprobe JSON output (duration in seconds, codec, resolution).
2. Target bitrate = floor((MAX_BYTES * 8 - overhead_bits) / duration), clamped to sane min/max so tiny clips don't get absurdly high bitrates and long ones stay legible.
3. Encode with that target; afterwards verify real file size against the limit — if over, re-encode once at a reduced bitrate (single retry cap, then give up with an honest error message rather than looping forever).

## Error handling  [HARDENING]
Unsupported/failed conversion replies with a user-friendly embed ("couldn't convert this file") and logs details server-side; the bot never crashes on malformed media. Audio-only MOVs handled gracefully (copy stream when no video, or fail with clear message).

## Dependency note  [JUSTIFY]
No new pip dependencies needed — ffprobe/ffmpeg are external binaries already required by the project; yt-dlp untouched here. This keeps requirements.txt lean and Termux-friendly (pkg install ffmpeg works there).