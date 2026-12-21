"""Unit tests for utils/lists_store.py (ROADMAP Phase 2).

Stdlib ``unittest`` only — no pytest, no new dependency (approved decision). Run with:

    .\\.venv\\Scripts\\python.exe -m unittest discover -s tests

Every test points the module singleton at a throwaway temp file via set_store_path(),
so production config/longterm_lists.json is never touched by this suite.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path

# Make sure "utils" and its dependencies are importable when run from the repo root.
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.lists_store import (  # noqa: E402
    BlacklistEntry,
    ListsStore,
    LongTermLists,
    _parse_lists,
    set_store_path,
)


class StoreTestCase(unittest.TestCase):
    """Base class giving each test its own isolated temp-file store."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(prefix="natsuki_test_")
        self.addCleanup(self.tmp_dir.cleanup)
        self.path = Path(self.tmp_dir.name) / "longterm_lists.json"
        set_store_path(self.path)

    def write_raw(self, data: dict) -> None:
        """Place arbitrary raw JSON on disk as if a legacy file had been dropped there."""
        self.path.write_text(json.dumps(data), encoding="utf-8")


class TestParsing(StoreTestCase):
    def test_defaults_when_file_missing(self) -> None:
        store = ListsStore(self.path)  # path does not exist yet
        data = store.load()
        self.assertEqual(data.blacklist, ())
        self.assertEqual(data.true_natsukians, ())
        self.assertEqual(data.whitelist, ())

    def test_parses_legacy_shape(self) -> None:
        self.write_raw(
            {
                "true_natsukians": [883054741263888384],
                "blacklist": [{"uid": 123, "reason": "spam"}],
                "whitelist": [],
            }
        )
        data = ListsStore(self.path).load()
        self.assertEqual(data.true_natsukians, (883054741263888384,))
        self.assertEqual(data.blacklist, (BlacklistEntry(123, "testman", "spam"),))

    def test_normalises_mixed_str_int_ids(self) -> None:
        """Legacy files mixed int/str IDs; everything must come out as int."""
        self.write_raw({"true_natsukians": ["111", 222], "blacklist": [{"uid": "333"}]})
        data = ListsStore(self.path).load()
        self.assertEqual(data.true_natsukians, (111, 222))
        self.assertIsInstance(data.blacklist[0].uid, int)

    def test_skips_malformed_entries_without_crashing(self) -> None:
        self.write_raw(
            {
                "true_natsukians": ["not-an-id", 5],
                "blacklist": [{"uid": "junk"}, {"uid": 7}, 9, {"uid": 7}],  # junk + dup
            }
        )
        data = ListsStore(self.path).load()
        self.assertEqual(data.true_natsukians, (5,))
        self.assertEqual(len(data.blacklist), 1)  # only the valid entry survives once

    def test_non_dict_top_level_uses_defaults(self) -> None:
        self.write_raw(["oops"])
        data = ListsStore(self.path).load()
        self.assertEqual(data, LongTermLists())


class TestPredicatesAndMutators(StoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.store = ListsStore(self.path)

    def test_add_and_membership(self) -> None:
        self.assertTrue(self.store.add_to_blacklist(42, "test reason"))
        self.assertTrue(self.store.is_blacklisted(42))
        self.assertEqual(self.store.get_reason(42), "test reason")

    def test_duplicate_add_is_noop(self) -> None:
        """Regression guard for the legacy duplicate-append bug."""
        self.assertTrue(self.store.add_to_blacklist(42, "first"))
        self.assertFalse(self.store.add_to_blacklist(42, "second"))
        # The FIRST reason must survive — no duplicates, no silent overwrite.
        self.assertEqual(len([e for e in self.store.load().blacklist if e.uid == 42]), 1)
        self.assertEqual(self.store.get_reason(42), "first")

    def test_remove(self) -> None:
        self.store.add_to_blacklist(42)
        self.assertTrue(self.store.remove_from_blacklist(42))
        self.assertFalse(self.store.is_blacklisted(42))
        # Removing an absent user is a no-op returning False.
        self.assertFalse(self.store.remove_from_blacklist(42))

    def test_reason_none_when_unlisted_or_empty(self) -> None:
        self.assertIsNone(self.store.get_reason(999))
        self.store.add_to_blacklist(7, "   ")  # whitespace-only reason normalises to empty
        self.assertIsNone(self.store.get_reason(7))

    def test_true_natsukian_via_listed_ids(self) -> None:
        # BOT_OWNER_ID is unset in this environment (or set); either way a listed ID passes.
        self.write_raw({"true_natsukians": [555]})
        data = ListsStore(self.path).load()
        store = ListsStore(self.path)
        self.assertTrue(store.is_true_natsukian(555))
        # Force a re-read of the raw file by building a fresh store over it.
        del data
        fresh = ListsStore(self.path)
        self.assertTrue(fresh.is_true_natsukian(555))
        self.assertFalse(fresh.is_true_natsukian(666))


class TestRoundTrip(StoreTestCase):
    def test_save_load_preserves_data(self) -> None:
        store = ListsStore(self.path)
        original = LongTermLists(
            true_natsukians=(1, 2),
            blacklist=(BlacklistEntry(3, "testMan2", "spam"), BlacklistEntry(4)),
            whitelist=(5,),
        )
        store.save(original)

        # Read straight from disk (fresh store) to prove persistence, not cache.
        reloaded = ListsStore(self.path).load()
        self.assertEqual(reloaded, original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
