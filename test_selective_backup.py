# Copyright (c) 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Offline selective-binary regression checks; no requests to ChatGPT are made."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import asset_recovery
import chatgpt_projects
import gpt_inventory
from backup_runtime import BackupRuntime
from file_selection import ALL_TYPE_KEYS, FileSelection, classify_file_type


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="selected_types_")
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.runtime = BackupRuntime(token="offline-test-token", out_dir=self.root,
                                     file_types=())
        self.cid = "11111111-2222-3333-4444-555555555555"

    def test_extension_groups_and_default(self):
        rows = {
            "test.png": "png", "test.JPG": "jpeg", "test.webp": "webp",
            "report.pdf": "pdf", "backup.zip": "zip", "x.7z": "archives_other",
            "script.py": "python", "web.tsx": "javascript",
            "page.html": "web_code", "main.rs": "code_other",
            "table.csv": "csv", "results.xlsx": "excel",
            "note.md": "text", "data.json": "structured_text",
            "slides.pptx": "office", "movie.mp4": "media", "unknown.name": "other"
        }
        for name, kind in rows.items():
            self.assertEqual(classify_file_type(name), kind, msg=name)
        self.assertEqual(classify_file_type("", "image/png"), "png")
        self.assertEqual(classify_file_type("", "application/pdf"), "pdf")
        self.assertEqual(FileSelection().enabled, frozenset(ALL_TYPE_KEYS))
        self.assertEqual(FileSelection().cache_key, "all")
        self.assertTrue(FileSelection(()).raw_only)
        with self.assertRaises(ValueError):
            FileSelection(["nonexistent_extension_group"])

    def test_raw_only_does_not_request_binary(self):
        self.assertFalse(self.runtime.wants_file("archive.zip"))
        target = self.root / "not_downloaded.pdf"
        with patch.object(self.runtime, "get_download_url", side_effect=AssertionError("Download attempted")):
            self.assertFalse(self.runtime.download_binary("fake-id", str(target), mime="application/pdf"))
        self.assertEqual(self.runtime._last_download_failure, "excluded_by_user")
        self.assertFalse(target.exists())

    def test_existing_verified_bytes_are_never_deleted(self):
        image = self.root / "existing.png"
        image.write_bytes(bytes.fromhex("89504e470d0a1a0a") + b"fixture-data" +
                          bytes.fromhex("0000000049454e44ae426082"))
        self.assertTrue(image.exists())
        # File choice never removes a verified or unverified on-disk original.
        self.assertFalse(self.runtime.wants_file("existing.png"))
        self.assertTrue(image.exists())

    def test_conversation_attachments_are_manifested_as_excluded(self):
        from unittest.mock import Mock
        runtime = self.runtime
        runtime._asset_pending = set()
        runtime._asset_manifest = {}
        runtime._current_conversation_id = self.cid
        dirs = {kind: str(self.root / kind) for kind in ("images", "documents", "artifacts")}
        msg = {"metadata": {"attachments": [{"file_id": "file_examplefixture",
                                                "name": "notes.pdf", "mime_type": "application/pdf"}]},
               "content": {"parts": []}}
        with patch.object(runtime, "get_download_url", side_effect=AssertionError("Download attempted")):
            runtime.extract_assets_for_node(msg, dirs, [])
        entry = runtime._asset_manifest["file_examplefixture"]
        self.assertEqual(entry["status"], "excluded_by_user")
        self.assertEqual(runtime.stats["assets_missing"], 0)
        self.assertEqual(runtime.stats["assets_excluded"], 1)
        self.assertFalse(runtime._asset_pending)

    def test_generated_artifact_preserved_as_reference_without_network(self):
        folder = self.root / "conversation"
        folder.mkdir()
        url = "sandbox:/mnt/data/research/export.zip"
        graph = {"conversation_id": self.cid,
                 "mapping": {"a": {"message": {"id": "m1", "content": {
                     "text": "[Download](" + url + ")"}}}}}
        manifest = {"generated_artifacts": [{"source_url": url,
                   "status": "referenced_not_downloaded"}]}
        (folder / "generated_artifacts_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with patch.object(asset_recovery, "_obtain", side_effect=AssertionError("Network attempted")):
            result = asset_recovery.recover_sandbox(self.runtime, folder, graph)
        saved = json.loads((folder / "generated_artifacts_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(result["attempts"], 0)
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(result["missing"], 0)
        self.assertEqual(saved["generated_artifacts"][0]["status"], "excluded_by_user")
        self.assertEqual(saved["generated_artifacts"][0]["source_url"], url)

    def test_project_files_respect_the_same_policy(self):
        project = {"id": "g-p-fixture", "folder": "project_fixture",
                   "files": [{"file_id": "file123", "name": "report.pdf",
                              "type": "application/pdf"}]}
        with patch.object(self.runtime, "download_binary", side_effect=AssertionError("Network attempted")):
            result = chatgpt_projects.download_project_files(self.runtime, [project])
        self.assertEqual(result, {"downloaded": 0, "missing": 0, "excluded": 1})
        ledger = json.loads((self.root / "projects" / "project_fixture" / "files_manifest.json").read_text("utf-8"))
        self.assertEqual(ledger[0]["status"], "excluded_by_user")

    def test_gpt_knowledge_respects_the_same_policy(self):
        path = self.root / "gpt_fixture"
        path.mkdir()
        index = {"records": [{"gpt_id": "g-fixture", "folder": path.name,
                             "knowledge_files": 1}], "knowledge_refs": 1,
                 "listing_complete": True}
        (self.root / "gpt_index.json").write_text(json.dumps(index), encoding="utf-8")
        (path / "knowledge_manifest.json").write_text(json.dumps({"files": [{
            "source_file_id": "file123", "original_name": "source.zip",
            "mime_type": "application/zip", "filename": "source_fixture.zip", "status": "missing"}]}),
            encoding="utf-8")
        with patch.object(self.runtime, "download_binary", side_effect=AssertionError("Network attempted")):
            result = gpt_inventory.download_gpt_knowledge(self.runtime, self.root, delay=0)
        self.assertEqual(result["attempted"], 0)
        self.assertEqual(result["unavailable"], 0)
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(result["remaining_known_missing"], 0)
        self.assertEqual(result["remaining_known_excluded"], 1)
        ledger = json.loads((path / "knowledge_manifest.json").read_text("utf-8"))
        self.assertEqual(ledger["files"][0]["status"], "excluded_by_user")


    def test_verifier_distinguishes_user_exclusions_from_missing_files(self):
        folder = Path(self.runtime.conv_root) / "excluded_fixture"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "raw_dag.json").write_text('{"mapping": {}}', encoding="utf-8")
        (folder / "transcript.md").write_text("# fixture", encoding="utf-8")
        (folder / "assets_manifest.json").write_text(json.dumps({
            "conversation_id": self.cid,
            "missing_asset_ids": [],
            "assets": {
                "f1": {"category": "documents", "filename": "report.pdf",
                       "mime": "application/pdf", "status": "excluded_by_user"}
            }
        }), encoding="utf-8")
        (folder / "generated_artifacts_manifest.json").write_text(json.dumps({
            "generated_artifacts": [{
                "source_url": "sandbox:/mnt/data/archive.zip",
                "status": "excluded_by_user"
            }]
        }), encoding="utf-8")
        result = self.runtime.verify_archive()
        self.assertEqual(result["excluded_assets"], 1)
        self.assertEqual(result["missing_assets"], 0)
        self.assertEqual(result["generated_artifact_references"], 1)
        self.assertEqual(result["generated_artifacts_excluded"], 1)
        self.assertEqual(result["generated_artifacts_missing"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
