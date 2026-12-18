# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""No-network regression tests. All fixtures are synthetic and isolated."""
import base64
import io
import json
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

from backup_runtime import BackupRuntime, valid_binary, file_hash, parse_session_limit
from backup_gui import MODES, parse_conversation_id


def fake_dag(with_images=False):
    parts = ["hello from user"]
    if with_images:
        parts.append({"content_type": "image_asset_pointer",
                      "asset_pointer": "sediment://file_dummy_image",
                      "metadata": {"dalle": None}, "mime_type": "image/png"})
    return {"title": "fixture", "update_time": "2026-10-12T00:00:00Z",
            "conversation_id": "11111111-2222-3333-4444-555555555555",
            "current_node": "n1", "mapping": {"n1": {"parent": None,
            "message": {"id": "n1", "author": {"role": "user"},
                        "metadata": {}, "content": {"parts": parts}}}}}


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.archive = Path(self.tmp.name) / "archive"
        self.runtime = BackupRuntime(token="fixture-token", out_dir=self.archive,
                                     on_event=lambda e: None)
        self.cid = "11111111-2222-3333-4444-555555555555"

    def test_exact_null_dalle_crash_regression(self):
        self.runtime.download_binary = lambda *a, **k: False
        self.runtime.request = lambda *a, **k: fake_dag(with_images=True)
        self.runtime.process_conversations([{"id": self.cid, "title": "fixture",
                                              "update_time": "2026-10-12T00:00:00Z"}])
        folder = Path(self.runtime.existing_disk_folders[self.cid])
        self.assertTrue((folder / "raw_dag.json").is_file())
        self.assertTrue((folder / "transcript.md").is_file())
        manifest = json.loads((folder / "assets_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["missing_asset_ids"]), 1)
        self.assertFalse(self.runtime.state["conversations"][self.cid]["files_extracted"])

    def test_resume_repairs_missing_transcript_from_raw_without_network(self):
        folder = self.archive / "conversations" / ("0001_fixture_" + self.cid)
        folder.mkdir(parents=True)
        (folder / "raw_dag.json").write_text(json.dumps(fake_dag()), encoding="utf-8")
        runtime = BackupRuntime(token="", out_dir=self.archive)
        runtime.request = lambda *a, **k: self.fail("Network request in offline repair")
        report = runtime.run_mode("repair")
        self.assertEqual(report["processed"], 1)
        self.assertTrue((folder / "transcript.md").is_file())

    def test_pagination_continues_when_has_missing_data_false(self):
        first = [{"id": "a" + str(i)} for i in range(50)]
        second = [{"id": "b" + str(i)} for i in range(7)]
        def request(endpoint, params, **kw):
            return {"items": first if params["offset"] == 0 else second,
                    "has_missing_data": False}
        self.runtime.request = request
        self.assertEqual(len(self.runtime.fetch_all_conversations()), 57)

    def test_pagination_stops_on_duplicate_page(self):
        page = [{"id": "a" + str(i)} for i in range(50)]
        self.runtime.request = lambda *a, **k: {"items": page}
        with self.assertRaisesRegex(RuntimeError, "Repeated"):
            self.runtime.fetch_all_conversations()

    def test_valid_png_and_incomplete_png(self):
        path = self.archive / "example.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"notpng")
        self.assertFalse(valid_binary(path, "image/png"))
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScL/nwAAAABJRU5ErkJggg==")
        path.write_bytes(png)
        self.assertTrue(valid_binary(path, "image/png"))
        path.write_bytes(png[:-12])
        self.assertFalse(valid_binary(path, "image/png"))

    def test_gui_modes_and_url_parser(self):
        self.assertEqual(MODES["Latest 250 sessions"], "latest250")
        url = "https://chatgpt.com/c/" + self.cid
        self.assertEqual(parse_conversation_id(url), self.cid)

    def test_download_saves_actual_png_bytes(self):
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScL/nwAAAABJRU5ErkJggg==")
        destination = self.archive / "images" / "downloaded.png"
        self.runtime.get_download_url = lambda fid: "https://example.com/fixture"
        class FakeResponse(io.BytesIO):
            def __init__(self):
                super().__init__(png)
                self.headers = {"Content-Length": str(len(png))}
        with patch("backup_runtime.urllib.request.urlopen", side_effect=lambda *a, **kw: FakeResponse()):
            self.assertTrue(self.runtime.download_binary("fixture", destination, mime="image/png"))
        self.assertEqual(destination.read_bytes(), png)

    def test_concurrent_archive_writer_is_rejected(self):
        from backup_runtime import archive_lock
        with archive_lock(self.archive):
            with self.assertRaisesRegex(RuntimeError, "Another backup"):
                with archive_lock(self.archive):
                    pass

    def test_pause_blocks_until_resume(self):
        runtime = self.runtime
        runtime.pause_event.clear()
        arrived = threading.Event()
        def run():
            runtime.gate()
            arrived.set()
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        self.assertFalse(arrived.wait(0.15))
        runtime.pause_event.set()
        self.assertTrue(arrived.wait(1.0))
        worker.join(1)

    def test_daily_schedule_configuration_without_creating_task(self):
        import backup_gui
        from types import SimpleNamespace
        old_vault = backup_gui.VAULT
        backup_gui.VAULT = self.archive / "fixture.dpapi"
        backup_gui.VAULT.write_text("encrypted_fixture", encoding="utf-8")
        try:
            with patch("backup_gui.subprocess.run", return_value=SimpleNamespace(
                    returncode=0, stdout="ok", stderr="")) as invoke:
                result = backup_gui.schedule_daily("08:00")
                self.assertIn("installed", result)
                self.assertEqual(invoke.call_count, 2)
                self.assertEqual(invoke.call_args_list[0].args[0][0], "schtasks.exe")
        finally:
            backup_gui.VAULT = old_vault

    def test_http_401_does_not_retry_indefinitely(self):
        import urllib.error
        from backup_runtime import AuthenticationExpired
        err = urllib.error.HTTPError("https://chatgpt.com/backend-api/conversations", 401,
                                     "Unauthorized", {}, None)
        with patch("backup_runtime.urllib.request.urlopen", side_effect=err) as backend:
            with self.assertRaises(AuthenticationExpired):
                self.runtime.request("/conversations")
            self.assertEqual(backend.call_count, 1)

    def test_raw_first_pass_saves_every_graph_before_asset_work(self):
        a = self.cid
        b = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        items = [{"id": a, "title": "alpha", "update_time": 123456},
                 {"id": b, "title": "beta", "update_time": 123456}]
        self.runtime.fetch_all_conversations = lambda maximum=None: items
        def get_graph(endpoint, *args, **kwargs):
            value = fake_dag()
            value["conversation_id"] = endpoint.rsplit("/", 1)[-1]
            value["update_time"] = 123456
            return value
        self.runtime.request = get_graph
        self.runtime.extract_custom_gpts = lambda: None
        def check_before_assets(rows):
            self.assertTrue(all((Path(self.runtime.existing_disk_folders[x["id"]]) /
                                 "raw_dag.json").is_file() for x in rows))
        self.runtime.process_conversations = check_before_assets
        self.runtime.run_mode("full")

    def test_latest_250_mode_caps_enumeration(self):
        selected = []
        self.runtime.fetch_all_conversations = lambda maximum=None: (selected.append(maximum) or [])
        self.runtime.extract_custom_gpts = lambda: None
        with patch("chatgpt_projects.collect_project_index", return_value=([], [])):
            with patch("chatgpt_projects.download_project_files", return_value={}):
                self.runtime.run_mode("latest250")
        self.assertEqual(selected, [250])

    def test_custom_recent_count_validation(self):
        self.assertEqual(parse_session_limit(" 10 "), 10)
        self.assertEqual(parse_session_limit(250), 250)
        self.assertEqual(parse_session_limit("0001"), 1)
        self.assertEqual(parse_session_limit(10000), 10000)
        for invalid in ("", " ", "0", "-1", "1.5", "10abc", "10001", 0, -1,
                        10001, True, False, 1.5, None):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    parse_session_limit(invalid)

    def test_latest_10_limits_selection_after_project_merge(self):
        original = [
            {"id": str(i), "title": "regular", "update_time": 1000 - i}
            for i in range(10)]
        project = {"id": "project-extra", "title": "project", "update_time": 2000}
        seen = {}
        def index(maximum=None):
            seen["requested"] = maximum
            return original[:maximum]
        self.runtime.fetch_all_conversations = index
        self.runtime.prefetch_raw_conversations = lambda items, force=False: None
        self.runtime.process_conversations = lambda items: seen.update(
            {"selected": items})
        self.runtime.extract_custom_gpts = lambda: None
        with patch("chatgpt_projects.collect_project_index",
                   return_value=([project], [])):
            with patch("chatgpt_projects.download_project_files", return_value={}):
                self.runtime.run_mode("latest250", session_limit="10")
        self.assertEqual(seen["requested"], 10)
        self.assertEqual(len(seen["selected"]), 10)
        self.assertEqual(seen["selected"][0]["id"], "project-extra")

    def test_invalid_count_aborts_before_any_archive_operation(self):
        self.runtime.fetch_all_conversations = lambda maximum=None: self.fail(
            "Invalid count reached the network")
        for value in (0, -10, "a lot", "500000"):
            with self.assertRaises(ValueError):
                self.runtime.run_mode("latest250", session_limit=value)
        with self.assertRaisesRegex(ValueError, "only to Latest"):
            self.runtime.run_mode("daily", session_limit=10)

    def test_daily_mode_stays_at_250(self):
        called = []
        self.runtime.fetch_all_conversations = lambda maximum=None: (
            called.append(maximum) or [])
        self.runtime.extract_custom_gpts = lambda: None
        with patch("chatgpt_projects.collect_project_index",
                   return_value=([], [])):
            with patch("chatgpt_projects.download_project_files", return_value={}):
                self.runtime.run_mode("daily")
        self.assertEqual(called, [250])

    def test_image_download_includes_conversation_context(self):
        self.runtime._current_conversation_id = self.cid
        self.runtime._asset_origin = "image_pointer"
        seen = []
        def source(endpoint, params, max_retries=2):
            seen.append(params)
            return {"download_url": "https://chatgpt.com/backend-api/estuary/content?x=1"}
        self.runtime.request = source
        result = self.runtime.get_download_url("file-fixture")
        self.assertIn("estuary/content", result)
        self.assertEqual(seen[0]["conversation_id"], self.cid)
        self.assertEqual(seen[0]["inline"], "false")

    def test_upload_download_url_fallback_is_bounded(self):
        self.runtime._asset_origin = "upload"
        self.runtime._current_conversation_id = self.cid
        seen = []
        def source(endpoint, params, max_retries=2):
            seen.append(params)
            return {"download_url": "https://example.com/signed"} if "post_id" in params else None
        self.runtime.request = source
        self.assertTrue(self.runtime.get_download_url("file-upload"))
        self.assertEqual(len(seen), 2)

    def test_chatgpt_signed_asset_headers_scoped(self):
        self.runtime.account_id = "dummy-account"
        own = self.runtime.binary_headers("https://chatgpt.com/backend-api/estuary/content?id=one")
        external = self.runtime.binary_headers("https://public-files.example.com/download")
        spoof = self.runtime.binary_headers("https://chatgpt.com.evil.example/backend-api/estuary/content")
        self.assertIn("Authorization", own)
        self.assertEqual(own["ChatGPT-Account-Id"], "dummy-account")
        self.assertNotIn("Authorization", external)
        self.assertNotIn("Authorization", spoof)

    def test_project_index_and_context_saved(self):
        from chatgpt_projects import collect_project_index
        pid = "g-p-fixture-one"
        project_conv = "bbbbbbbb-1111-2222-3333-444444444444"
        def serve(endpoint, params, max_retries=2):
            if endpoint == "/gizmos/snorlax/sidebar":
                return {"items": [{"gizmo": {"gizmo": {
                    "id": pid, "display": {"name": "Project fixture"},
                    "instructions": "Instruction fixture", "gizmo_type": "snorlax"},
                    "files": [{"file_id": "file-fixture", "name": "image.png", "type": "image/png"}]}}],
                    "cursor": None}
            if endpoint.endswith("/conversations"):
                return {"items": [{"id": project_conv, "title": "Project session",
                                    "update_time": "2026-10-12T10:00:00Z"}], "cursor": None}
            raise AssertionError("Unknown endpoint: " + endpoint)
        self.runtime.request = serve
        found, projects = collect_project_index(self.runtime)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["id"], project_conv)
        self.assertEqual(len(projects), 1)
        self.assertEqual(projects[0]["files"][0]["file_id"], "file-fixture")
        root = self.archive / "projects" / projects[0]["folder"]
        self.assertIn("Instruction fixture", (root / "instructions.md").read_text(encoding="utf-8"))
        self.assertTrue((root / "conversations_index.json").is_file())

    def test_project_files_missing_explicitly_manifested(self):
        from chatgpt_projects import download_project_files
        project = {"id": "g-p-fixture", "name": "Fixture", "folder": "Fixture_g-p-fixture",
                   "files": [{"file_id": "file-123", "name": "slide.png",
                              "type": "image/png"}]}
        self.runtime.download_binary = lambda *a, **kw: False
        report = download_project_files(self.runtime, [project])
        self.assertEqual(report["missing"], 1)
        path = self.archive / "projects" / project["folder"] / "files_manifest.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))[0]["status"], "missing")

    def test_end_to_end_regular_and_project_assets(self):
        regular = self.cid
        project = "99999999-aaaa-bbbb-cccc-dddddddddddd"
        project_id = "g-p-test-fixture"
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScL/nwAAAABJRU5ErkJggg==")
        pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
        def backend(endpoint, params=None, **kw):
            if endpoint == "/conversations":
                return {"items": [{"id": regular, "title": "Regular",
                                    "update_time": "2026-10-12T10:00:00Z"}]}
            if endpoint == "/gizmos/snorlax/sidebar":
                return {"items": [{"gizmo": {"gizmo": {
                    "id": project_id, "display": {"name": "Project"},
                    "instructions": "Private fixture", "gizmo_type": "snorlax"},
                    "files": [{"file_id": "project-pdf", "name": "source.pdf",
                               "type": "application/pdf"}]}}], "cursor": None}
            if endpoint.endswith("/conversations") and "/gizmos/" in endpoint:
                return {"items": [{"id": project, "title": "Project chat",
                                    "update_time": "2026-10-12T09:00:00Z"}],
                        "cursor": None}
            if endpoint.startswith("/conversation/"):
                data = fake_dag(with_images=True)
                data["conversation_id"] = endpoint.rsplit("/", 1)[-1]
                data["update_time"] = "2026-10-12T10:00:00Z"
                return data
            if endpoint.startswith("/files/download/"):
                fid = endpoint.rsplit("/", 1)[-1]
                ext = "pdf" if fid == "project-pdf" else "png"
                return {"download_url": "https://signed.example.com/" + fid + "." + ext}
            if endpoint == "/gizmos/mine":
                return {"gizmos": []}
            raise AssertionError("Unexpected endpoint " + endpoint)
        class BytesResponse(io.BytesIO):
            def __init__(self, payload):
                super().__init__(payload)
                self.headers = {"Content-Length": str(len(payload))}
        def signed_download(request, timeout=45):
            url = request.full_url
            return BytesResponse(pdf if url.endswith(".pdf") else png)
        self.runtime.request = backend
        with patch("backup_runtime.urllib.request.urlopen", side_effect=signed_download):
            result = self.runtime.run_mode("full")
        self.assertEqual(result["processed"], 2)
        self.assertEqual(result["assets_missing"], 0)
        self.assertEqual(result["assets_ok"], 2)
        self.assertEqual(self.runtime.verify_archive()["image_files"], 2)
        self.assertTrue(all(x["files_extracted"] for x in self.runtime.state["conversations"].values()))
        project_dir = next((self.archive / "projects").glob("Project_*"))
        self.assertEqual(len(list((project_dir / "files").glob("*.pdf"))), 1)
        self.assertEqual(len(list((self.archive / "conversations").glob("*/raw_dag.json"))), 2)

    def test_workspace_identity_is_read_from_local_token_claims(self):
        payload = {"https://api.openai.com/auth": {"chatgpt_account_id": "fixture-workspace"}}
        encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
        runtime = BackupRuntime(token="h." + encoded + ".s", out_dir=self.archive)
        self.assertEqual(runtime.account_id, "fixture-workspace")

    def test_old_raw_version_is_preserved_on_refresh(self):
        original = fake_dag()
        destination = self.archive / "conversations" / "test" / "raw_dag.json"
        self.runtime.save_raw_archive(destination, original)
        updated = dict(original)
        updated["title"] = "new title"
        self.runtime.save_raw_archive(destination, updated)
        history = list((destination.parent / "history").glob("raw_dag_*.json"))
        self.assertEqual(len(history), 1)
        self.assertEqual(json.loads(history[0].read_text(encoding="utf-8"))["title"], "fixture")
        self.assertEqual(json.loads(destination.read_text(encoding="utf-8"))["title"], "new title")

    def test_expired_and_valid_jwt_preflight(self):
        import time
        from backup_gui import seconds_until_token_expiry
        for amount in (-30, 3600):
            claims = {"exp": int(time.time()) + amount}
            encoded = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
            remaining = seconds_until_token_expiry("h." + encoded + ".s")
            self.assertEqual(remaining > 0, amount > 0)
        self.assertIsNone(seconds_until_token_expiry("invalid"))

    def test_project_files_include_gizmo_id_first(self):
        self.runtime._asset_origin = "project_file"
        self.runtime._current_project_id = "g-p-fixture-project"
        self.runtime._current_conversation_id = None
        captured = []
        def mock_request(endpoint, params, max_retries=2):
            captured.append(params)
            return {"download_url": "https://signed.example.com/one"}
        self.runtime.request = mock_request
        self.assertTrue(self.runtime.get_download_url("file-project"))
        self.assertEqual(captured[0]["gizmo_id"], "g-p-fixture-project")
        self.assertEqual(len(captured), 1)

    def test_nested_gpt_inventory_preserves_config_and_missing_knowledge(self):
        from gpt_inventory import preserve_gpts_from_response
        resource = {"gizmo": {"id": "g-fixture", "display": {"name": "Knowledge GPT"},
                              "instructions": "Source instructions"},
                    "files": [{"file_id": "file-fixture", "name": "user-manual.pdf",
                               "type": "application/pdf"}], "tools": []}
        response = {"cuts": [
            {"info": {"id": "mine"}, "list": {"items": [{"resource": resource}],
                                               "cursor": "opaque-cursor"}},
            {"info": {"id": "recent"}, "list": {"items": [{"resource": resource}],
                                                 "cursor": None}}]}
        result = preserve_gpts_from_response(response, self.archive / "gpt-out")
        self.assertEqual(result["unique_gpts"], 1)
        self.assertEqual(result["knowledge_refs"], 1)
        self.assertEqual(result["missing_knowledge"], 1)
        self.assertFalse(result["listing_complete"])
        directory = next(path for path in (self.archive / "gpt-out").iterdir() if path.is_dir())
        self.assertIn("Source instructions",
                      (directory / "instructions.md").read_text(encoding="utf-8"))
        raw = json.loads((directory / "resource.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["gizmo"]["id"], "g-fixture")
        manifest = json.loads((directory / "knowledge_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["files"][0]["status"], "missing")
        self.assertFalse(manifest["all_files_saved"])

    def test_webp_served_as_png_is_preserved_and_converted(self):
        from importlib.util import find_spec
        if find_spec("PIL") is None:
            self.skipTest("Optional Pillow dependency is not installed.")
        from PIL import Image
        payload = io.BytesIO()
        Image.new("RGB", (2, 2), (12, 34, 56)).save(payload, "WEBP")
        native = payload.getvalue()
        destination = self.archive / "images" / "mismatched.png"
        self.runtime.get_download_url = lambda asset_id: "https://signed.example.com/source"
        class Reply(io.BytesIO):
            def __init__(self):
                super().__init__(native)
                self.headers = {"Content-Type": "image/webp",
                                "Content-Length": str(len(native))}
        with patch("backup_runtime.urllib.request.urlopen",
                   side_effect=lambda *args, **kw: Reply()):
            saved = self.runtime.download_binary("file-mismatch", str(destination),
                                                 mime="image/png", max_retries=1)
        self.assertTrue(saved)
        self.assertTrue(valid_binary(destination, "image/png"))
        provenance = self.runtime._download_provenance[str(destination)]
        self.assertTrue(provenance["converted"])
        self.assertEqual(provenance["original_mime"], "image/webp")
        original = destination.parent / provenance["original_filename"]
        self.assertEqual(original.read_bytes(), native)
        self.assertTrue(valid_binary(original, "image/webp"))
        self.assertEqual(provenance["original_sha256"], file_hash(original))

    def test_debugger_redacts_authorization_headers(self):
        try:
            raise ValueError("Authorization: Bearer SECRET_DUMMY_VALUE")
        except ValueError as error:
            self.runtime.report_exception(error, "fixture")
        path = self.archive / "diagnostics" / "errors.jsonl"
        report = path.read_text(encoding="utf-8")
        self.assertNotIn("SECRET_DUMMY_VALUE", report)
        self.assertIn("[REDACTED]", report)

    def test_gpt_knowledge_is_resumable_and_hashes_real_bytes(self):
        from gpt_inventory import preserve_gpts_from_response, download_gpt_knowledge
        resource = {"gizmo": {"id": "g-knowledge-fixture",
                              "display": {"name": "Fixture GPT"},
                              "instructions": "Fixture instructions"},
                    "files": [{"file_id": "file-test", "name": "knowledge.pdf",
                               "type": "application/pdf"}]}
        listing = {"cuts": [{"info": {"id": "mine"},
                             "list": {"items": [{"resource": resource}],
                                      "cursor": None}}]}
        out = self.archive / "gpt_knowledge_fixture"
        preserve_gpts_from_response(listing, out)
        payload = b"%PDF-1.4\\n1 0 obj\\n<< /Type /Catalog >>\\nendobj\\n%%EOF"
        called = []
        def fake_binary(fid, target, mime="", **kwargs):
            called.append(fid)
            file = Path(target)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(payload)
            return True
        self.runtime.download_binary = fake_binary
        first = download_gpt_knowledge(self.runtime, out, delay=0)
        self.assertEqual(first["downloaded"], 1)
        self.assertEqual(first["remaining_known_missing"], 0)
        self.assertEqual(called, ["file-test"])
        self.runtime.download_binary = lambda *a, **kw: self.fail("Do not download verified file twice")
        again = download_gpt_knowledge(self.runtime, out, delay=0)
        self.assertEqual(again["already_saved"], 1)
        self.assertEqual(again["downloaded"], 0)
        self.assertEqual(again["remaining_known_missing"], 0)

    def test_generated_artifact_link_blocks_false_complete_status(self):
        cid = self.cid
        directory = self.archive / "conversations" / ("0042_fixture_" + cid)
        directory.mkdir(parents=True, exist_ok=True)
        source = {"conversation_id": cid, "title": "Artifact fixture",
                  "update_time": "2026-10-12T09:00:00Z",
                  "current_node": "node1",
                  "mapping": {"node1": {"parent": None, "message": {
                      "id": "node1", "author": {"role": "assistant"},
                      "content": {"content_type": "text",
                                  "parts": ["See [file](sandbox:/mnt/data/report.zip)"]},
                      "metadata": {}}}}}
        (directory / "raw_dag.json").write_text(json.dumps(source), encoding="utf-8")
        runtime = BackupRuntime(token="fixture", out_dir=self.archive)
        runtime.existing_disk_folders[cid] = str(directory)
        with patch("asset_recovery._obtain", return_value=(None, "http_403")) as obtain:
            runtime.process_conversations([{"id": cid, "title": "Artifact fixture",
                                            "update_time": "2026-10-12T09:00:00Z"}])
        obtain.assert_called()
        saved = runtime.state["conversations"][cid]
        self.assertFalse(saved["files_extracted"])
        self.assertEqual(saved["generated_artifacts_missing"], 1)
        manifest = json.loads((directory / "generated_artifacts_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["generated_artifacts"][0]["status"], "referenced_not_downloaded")

    def test_secure_token_roundtrip_on_windows(self):
        import os
        import backup_gui
        if os.name != "nt":
            self.skipTest("DPAPI is Windows-only")
        old_vault = backup_gui.VAULT
        backup_gui.VAULT = self.archive / "fixture.dpapi"
        try:
            backup_gui.secure_token("encrypt", "dummy-fixture-token")
            self.assertNotIn("dummy-fixture-token", backup_gui.VAULT.read_text(encoding="utf-8"))
            self.assertEqual(backup_gui.secure_token("decrypt"), "dummy-fixture-token")
        finally:
            backup_gui.VAULT = old_vault


if __name__ == "__main__":
    unittest.main(verbosity=2)
