"""One-time forward migration: legacy longterm_lists.json → config/longterm_lists.json.

Standalone on purpose: runnable with plain Python from anywhere, importing NOTHING from
the bot package (so it also works before the venv is set up). It carries its own tiny
atomic-write helper instead of pulling in utils/json_store.py.

Usage:
    python scripts/migrate_longterm_lists.py --source "<legacy file>" [--dest <new file>]
                                             [--dry-run] [--force]

Behaviour (PHASE_2_PLAN.md §3.4):
- Source must contain the three legacy keys; missing key → clear error, exit 1.
- Mixed str/int IDs are normalised to int; malformed entries are skipped with a stderr
  warning instead of crashing.
- Destination is refused if it already exists unless --force (idempotent re-runs safe).
- Writes go through tempfile + os.replace so an interrupted run can't leave junk behind.
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Where the migrated file lands when no --dest is given (repo-root config/ folder, same
# place as presence.json). Computed from this script's location so it works from any CWD.
DEFAULT_DEST = Path(__file__).resolve().parent.parent / "config" / "longterm_lists.json"


def warn(message: str) -> None:
    """Warnings go to stderr; the summary goes to stdout."""
    print(f"[warn] {message}", file=sys.stderr)


def coerce_id(value, context: str):
    """str/int Discord ID → int, or None when unreadable."""
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        warn(f"skipping malformed ID {value!r} in '{context}'")
        return None


def parse_ids(raw_list, key: str) -> list[int]:
    """Normalise a plain-ID list to unique ints, preserving order."""
    if not isinstance(raw_list, list):
        warn(f"'{key}' is not a list; treating it as empty.")
        return []
    ids = [uid for item in raw_list if (uid := coerce_id(item, key)) is not None]
    # dict.fromkeys de-dupes while keeping insertion order.
    return list(dict.fromkeys(ids))


def parse_blacklist(raw_list) -> tuple[list[dict], int]:
    """Normalise the legacy blacklist to [{uid:int, reason:str}]; returns (entries, skipped)."""
    if not isinstance(raw_list, list):
        warn("'blacklist' is not a list; treating it as empty.")
        return [], 0

    entries: list[dict] = []
    seen: set[int] = set()
    skipped = 0
    for item in raw_list:
        if isinstance(item, dict):
            uid = coerce_id(item.get("uid", ""), "blacklist")
            reason = str(item.get("reason", "") or "").strip()
        else:
            # Bare int entries are tolerated; they simply get no reason.
            uid = coerce_id(item, "blacklist")
            reason = ""
        if uid is None or uid in seen:
            skipped += 1
            warn(f"skipped malformed/duplicate blacklist entry {item!r}")
            continue
        seen.add(uid)
        entries.append({"uid": uid, "reason": reason})
    return entries, skipped


def atomic_write_json(path: Path, data: dict) -> None:
    """Write *data* atomically: temp file in the same directory, then os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())  # best-effort durability before the rename
        os.replace(tmp_path, path)  # atomic on Windows (MoveFileEx) and POSIX
    finally:
        tmp_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate legacy longterm_lists.json to the v3 schema.")
    parser.add_argument("--source", required=True, type=Path, help="path to the legacy JSON file")
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST, help=f"destination (default: {DEFAULT_DEST})")
    parser.add_argument("--dry-run", action="store_true", help="parse and report only; write nothing")
    parser.add_argument("--force", action="store_true", help="overwrite an existing destination file")
    args = parser.parse_args()

    # --- 1. Read + validate the source -------------------------------------------
    if not args.source.is_file():
        print(f"error: source file not found: {args.source}", file=sys.stderr)
        return 1
    try:
        raw = json.loads(args.source.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"error: cannot read/parse {args.source}: {exc}", file=sys.stderr)
        return 1

    if not isinstance(raw, dict):
        print("error: legacy file must be a JSON object.", file=sys.stderr)
        return 1

    required_keys = {"true_natsukians", "blacklist", "whitelist"}
    missing = required_keys - raw.keys()
    if missing:
        print(f"error: legacy file is missing key(s): {', '.join(sorted(missing))}", file=sys.stderr)
        return 1

    # --- 2. Normalise -------------------------------------------------------------
    true_natsukians = parse_ids(raw["true_natsukians"], "true_natsukians")
    whitelist = parse_ids(raw["whitelist"], "whitelist")
    blacklist, skipped = parse_blacklist(raw["blacklist"])

    migrated = {
        "schema_version": 1,
        "true_natsukians": true_natsukians,
        "blacklist": blacklist,
        "whitelist": whitelist,
    }

    # --- 3. Report -------------------------------------------------------------
    print(f"Source : {args.source}")
    print(f"Dest   : {'(dry-run, not written)' if args.dry_run else args.dest}")
    print(f"Migrated: {len(true_natsukians)} true Natsukian(s), "
          f"{len(blacklist)} blacklist entr(y/ies), {len(whitelist)} whitelist ID(s)")
    if skipped:
        print(f"Skipped : {skipped} malformed/duplicate blacklist entrie(s) (see warnings above)")

    # --- 4. Write -----------------------------------------------------------------
    if args.dry_run:
        return 0

    if args.dest.exists() and not args.force:
        print(
            f"error: destination already exists: {args.dest}\n"
            "       re-run with --force to overwrite it (data there will be replaced).",
            file=sys.stderr,
        )
        return 1

    try:
        atomic_write_json(args.dest, migrated)
    except OSError as exc:
        print(f"error: failed to write {args.dest}: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote : {args.dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
