# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Isolated merge tests; never use the user's actual archive as a fixture."""
import json
import tempfile
import unittest
from pathlib import Path

from backup_runtime import archive_lock, file_hash
from merge_raw_recovery import reconcile

CID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"

class MergeRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.primary = root / "archive"
        self.stage = root / "recovery"
        self.source = self.stage / "conversations" / ("0001_fixture_" + CID)
        self.source.mkdir(parents=True)
        (self.source / "raw_dag.json").write_text(
            json.dumps({"conversation_id": CID, "mapping": {"n1": {"message": {"content": {"parts": ["hello"]}}}}}),
            encoding="utf-8")
        (self.source / "transcript.md").write_text("verbatim fixture", encoding="utf-8")

    def test_preview_and_idempotent_merge_preserve_source(self):
        preview = reconcile(self.primary, self.stage, commit=False)
        self.assertEqual(preview["not_copied"], 1)
        self.assertFalse((self.primary / "conversations").exists())
        first = reconcile(self.primary, self.stage, commit=True)
        self.assertEqual(first["copied"], 1)
        self.assertEqual(first["not_copied"], 0)
        target = self.primary / "conversations" / self.source.name
        self.assertEqual(file_hash(target / "raw_dag.json"), file_hash(self.source / "raw_dag.json"))
        self.assertTrue(self.source.joinpath("raw_dag.json").exists())
        repeat = reconcile(self.primary, self.stage, commit=True)
        self.assertEqual(repeat["copied"], 0)
        self.assertEqual(repeat["already_present"], 1)
        self.assertEqual(repeat["conflicting_existing"], 0)

    def test_active_backup_lock_prevents_merge(self):
        self.primary.mkdir(parents=True)
        with archive_lock(self.primary):
            with self.assertRaises(RuntimeError):
                reconcile(self.primary, self.stage, commit=True)
        self.assertFalse((self.primary / "conversations").exists())

if __name__ == "__main__":
    unittest.main(verbosity=2)
