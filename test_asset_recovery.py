# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Isolated unit and integration tests for the script-only asset recovery adapter."""
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import asset_recovery as ar
from backup_runtime import valid_binary


class RuntimeStub:
    token = "fixture-token"
    account_id = None

    def gate(self):
        pass


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.cid = "11111111-2222-3333-4444-555555555555"
        self.url = "sandbox:/mnt/data/exports/report.csv"
        self.graph = {
            "conversation_id": self.cid,
            "mapping": {"n1": {"message": {
                "id": "message1",
                "author": {"role": "tool", "name": "fixture"},
                "content": {"content_type": "execution_output",
                            "text": "[Download](" + self.url + ")"}}}}}
        self.manifest_path = self.folder / "generated_artifacts_manifest.json"
        self.manifest_path.write_text(json.dumps({
            "conversation_id": self.cid,
            "generated_artifacts": [{"source_url": self.url,
                                     "relative_path": "exports/report.csv",
                                     "status": "referenced_not_downloaded"}],
            "artifacts_linked": 1,
            "artifacts_binary_verified": 0}), encoding="utf-8")

    def test_reference_classification(self):
        ref = ar.classify_reference(
            "sediment://ab7823#file_000000008478822fa06b33d09860de3d#p_0.jpg")
        self.assertEqual(ref.kind, "composite_image")
        self.assertEqual(ref.base_file_id, "file_000000008478822fa06b33d09860de3d")
        self.assertEqual(ref.derivative, "p_0.jpg")
        self.assertEqual(ar.classify_reference("file_00000000b76481f78a8cb0fb0ca1e6de").kind,
                         "ordinary_file")

    def test_path_safety(self):
        for url in ("sandbox:/mnt/data/../secrets.txt",
                    "sandbox:/mnt/data/%2e%2e/secrets.txt",
                    "sandbox:/mnt/data/C:/secret.txt",
                    "sandbox:/mnt/data/CON",
                    "sandbox:/mnt/data/foo\\..\\secret",
                    "https://somewhere.example/file.zip"):
            self.assertIsNone(ar.safe_artifact_path(url), msg=url)
        self.assertEqual(str(ar.safe_artifact_path(self.url)), str(Path("exports/report.csv")))

    def test_origin_message_mapping(self):
        self.assertEqual(ar.source_message_ids(self.graph)[self.url], ["message1"])

    def test_source_api_download_and_sha(self):
        with patch("asset_recovery._obtain", return_value=(b"example,col\nvalue,1\n", "ok")) as request:
            result = ar.recover_sandbox(RuntimeStub(), self.folder, self.graph)
        self.assertEqual(result["newly_saved"], 1)
        self.assertEqual(result["missing"], 0)
        downloaded = self.folder / "artifacts" / "exports" / "report.csv"
        self.assertEqual(downloaded.read_bytes(), b"example,col\nvalue,1\n")
        result_manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        entry = result_manifest["generated_artifacts"][0]
        self.assertEqual(entry["status"], "verified_source_api")
        self.assertEqual(entry["sha256"], hashlib.sha256(downloaded.read_bytes()).hexdigest())
        self.assertEqual(request.call_count, 1)

    def test_403_preserves_missing_and_avoids_second_route(self):
        with patch("asset_recovery._obtain", return_value=(None, "http_403")) as request:
            result = ar.recover_sandbox(RuntimeStub(), self.folder, self.graph)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(result["newly_saved"], 0)
        self.assertEqual(result["failure_counts"], {"http_403": 1})
        entry = json.loads(self.manifest_path.read_text(encoding="utf-8"))["generated_artifacts"][0]
        self.assertEqual(entry["status"], "referenced_not_downloaded")
        self.assertEqual(entry["recovery_error"], "http_403")
        self.assertFalse((self.folder / "artifacts" / "exports" / "report.csv").exists())

    def test_challenge_pauses_remaining_artifacts_without_more_requests(self):
        ledger = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        ledger["generated_artifacts"].append({
            "source_url": "sandbox:/mnt/data/exports/second.csv",
            "relative_path": "exports/second.csv",
            "status": "referenced_not_downloaded"})
        self.manifest_path.write_text(json.dumps(ledger), encoding="utf-8")
        with patch("asset_recovery._obtain", return_value=(None, "cloudflare_challenge")) as call:
            outcome = ar.recover_sandbox(RuntimeStub(), self.folder, self.graph)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(outcome["security_block"], "cloudflare_challenge")
        self.assertEqual(outcome["missing"], 2)
        result = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(result["generated_artifacts"][1]["recovery_error"],
                         "paused_after_cloudflare_challenge")

    def test_offline_preserves_missing(self):
        runtime = RuntimeStub()
        runtime.token = ""
        with patch("asset_recovery._obtain") as request:
            result = ar.recover_sandbox(runtime, self.folder, self.graph, offline=True)
        self.assertEqual(result["newly_saved"], 0)
        request.assert_not_called()

    def test_file_format_and_collision(self):
        p = self.folder / "sample.zip"
        p.write_bytes(b"not a zip")
        self.assertFalse(valid_binary(p, "application/zip"))
        with zipfile.ZipFile(p, "w") as zip_file:
            zip_file.writestr("manifest.csv", "ok")
        self.assertTrue(valid_binary(p, "application/zip"))
        self.assertTrue(ar.format_valid(p))
        p.write_bytes(b"not a zip")
        self.assertFalse(ar.format_valid(p))
        collision = self.folder / "target.csv"
        collision.write_bytes(b"existing")
        self.assertEqual(ar._store(collision, b"different"), (False, "existing_destination_conflict"))
        self.assertEqual(collision.read_bytes(), b"existing")

    def test_streaming_download_returns_disk_file(self):
        from types import SimpleNamespace
        binary = b"test,data\\n" * 100000
        class FakeResponse(io.BytesIO):
            def __init__(self):
                super().__init__(binary)
                self.status = 200
                self.headers = {"Content-Type": "text/csv"}
        opener = SimpleNamespace(open=lambda *args, **kwargs: FakeResponse())
        with patch("asset_recovery.urllib.request.build_opener", return_value=opener):
            status, result, mime, redirect = ar._request(
                "https://chatgpt.com/backend-api/fixture", {"Authorization": "Bearer fixture"})
        self.assertEqual(status, 200)
        self.assertIsInstance(result, Path)
        self.assertEqual(result.stat().st_size, len(binary))
        self.assertEqual(result.read_bytes(), binary)
        result.unlink()

    def test_first_party_signed_link_uses_existing_account_authorization(self):
        from backup_runtime import BackupRuntime
        runtime = BackupRuntime(token="fixture-token", out_dir=self.folder / "mocked")
        first_party = "https://chatgpt.com/backend-api/estuary/content?file=fixture"
        calls = []
        def respond(url, headers):
            calls.append((url, headers))
            if len(calls) == 1:
                return 200, json.dumps({"download_url": first_party}).encode(), "application/json", ""
            return 200, b"%PDF-1.4\\n%%EOF", "application/pdf", ""
        with patch("asset_recovery._request", side_effect=respond):
            data, result = ar._obtain(runtime, "/conversation/id/interpreter/download",
                                      {"sandbox_path": "/mnt/data/fixture.pdf"})
        self.assertEqual(result, "ok")
        self.assertEqual(data, b"%PDF-1.4\\n%%EOF")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][1]["Authorization"], "Bearer fixture-token")

    def test_external_signed_link_never_receives_account_token(self):
        from backup_runtime import BackupRuntime
        runtime = BackupRuntime(token="fixture-token", out_dir=self.folder / "mocked")
        outside = "https://downloads.example.org/file.pdf?signature=fixture"
        headers_seen = []
        def respond(url, headers):
            headers_seen.append(headers)
            if len(headers_seen) == 1:
                return 200, json.dumps({"download_url": outside}).encode(), "application/json", ""
            return 200, b"%PDF-1.4\\n%%EOF", "application/pdf", ""
        with patch("asset_recovery._request", side_effect=respond):
            data, result = ar._obtain(runtime, "/conversation/id/interpreter/download",
                                      {"sandbox_path": "/mnt/data/fixture.pdf"})
        self.assertEqual(result, "ok")
        self.assertEqual(len(headers_seen), 2)
        self.assertNotIn("Authorization", headers_seen[1])

    def test_cloudflare_security_challenge_is_not_retried(self):
        with patch("asset_recovery._obtain", return_value=(None, "cloudflare_challenge")) as request:
            result = ar.recover_sandbox(RuntimeStub(), self.folder, self.graph)
        self.assertEqual(result["failure_counts"], {"cloudflare_challenge": 1})
        self.assertEqual(request.call_count, 1)

    def test_file_url_403_propagates_without_auth_workaround(self):
        with patch("asset_recovery._request", return_value=(403, b"", "", "")) as req:
            data, reason = ar._obtain(RuntimeStub(),
                "/conversation/" + self.cid + "/download_from_sandbox/v2",
                {"sandbox_path": "/mnt/data/exports/report.csv", "message_id": "message1"})
        self.assertIsNone(data)
        self.assertEqual(reason, "http_403")
        self.assertEqual(req.call_count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
