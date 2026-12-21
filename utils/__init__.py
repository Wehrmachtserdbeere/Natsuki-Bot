"""Shared helper package.

Present so far: json_store.py (atomic+cached JSON, Phase 0), lists_store.py + checks.py
(long-term lists store and the @not_blacklisted / @true_natsuki_only decorators, Phase 2).

Planned additions in later phases: media.py (ffprobe helpers for the converter cog) and an
@nsfw_channel decorator once NSFW content actually exists (deferred per PHASE_2_PLAN.md §8).
"""