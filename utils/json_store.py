"""Atomic + cached JSON storage (ROADMAP Phase 0, per data_layer_suggestions.md).

Why this module exists: the old bot re-read longterm_lists.json from disk on every
event check and wrote ad hoc, so a crash mid-write could corrupt data and repeated
reads were wasteful. JsonStore fixes both problems:

- ``save()`` writes to a temp file in the SAME directory as the target, then renames
  it over the old file (Path.replace → atomic MoveFileEx/rename on Windows and POSIX).
  A process dying mid-save can never leave a half-written JSON file behind.
- ``load()`` caches the parsed data in memory; repeated reads cost nothing and are
  always kept consistent with the last save through this store.

All paths use pathlib so this behaves identically on Windows and Termux/Linux.
"""

import copy
import json
import logging
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class JsonStore:
    """Reads/writes one JSON file with an in-memory cache and atomic saves."""

    def __init__(self, path: str | Path, default: Any) -> None:
        self.path = Path(path)
        # deepcopy so the shared default can never be mutated through cached reads.
        self._default = copy.deepcopy(default)
        self._cache: tuple[bool, Any] = (False, None)  # (loaded?, data)

    def load(self) -> Any:
        """Return current data; disk is only touched on the first read."""
        if self._cache[0]:
            return copy.deepcopy(self._cache[1])

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            logger.info("JsonStore '%s' not found yet; starting from defaults.", self.path)
            data = copy.deepcopy(self._default)
        except json.JSONDecodeError as exc:
            # Corrupt file: keep the bot running on defaults rather than crashing.
            logger.error("JsonStore '%s' is corrupt (%s); starting from defaults.", self.path, exc)
            data = copy.deepcopy(self._default)

        self._cache = (True, data)
        return copy.deepcopy(data)

    def save(self, data: Any) -> None:
        """Persist *data* atomically and refresh the cache."""
        snapshot = copy.deepcopy(data)
        self.path.parent.mkdir(parents=True, exist_ok=True)

        # Same-directory temp file guarantees the rename stays on one filesystem.
        tmp_file = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.path.parent, delete=False, suffix=".tmp"
        )
        tmp_path = Path(tmp_file.name)
        try:
            with tmp_file as fh:  # closes + flushes before the rename below
                json.dump(snapshot, fh, indent=2, ensure_ascii=False)
            tmp_path.replace(self.path)  # atomic on Windows (MoveFileEx) and POSIX
        except OSError:
            logger.exception("Atomic write to '%s' failed.", self.path)
            raise
        finally:
            # After a successful rename this name no longer exists, so the unlink is
            # skipped; if dumping or renaming failed it removes the leftover temp file.
            tmp_path.unlink(missing_ok=True)

        self._cache = (True, snapshot)