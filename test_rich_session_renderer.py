# © 2026 P. Procyk. All rights reserved.
# Proprietary and confidential intellectual property of P. Procyk.
# Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"""Regression tests for faithful readable exports and loss-aware artifact references."""
import json
import tempfile
import unittest
from pathlib import Path
from session_recovery_v2 import build_one, render_message

class RichSessionTests(unittest.TestCase):
    def test_render_source_code_and_tool_output(self):
        code={"id":"1","author":{"role":"assistant","name":None},
              "content":{"content_type":"code","text":"print('test')","language":"python"},
              "metadata":{"model_slug":"fixture-model"}}
        result=render_message(code)
        self.assertIn("print('test')",result)
        self.assertIn("code",result)
        tool={"id":"2","author":{"role":"tool","name":"container.exec"},
              "content":{"content_type":"execution_output","text":"result is visible"},
              "metadata":{}}
        output=render_message(tool)
        self.assertIn("result is visible",output)
        self.assertIn("container.exec",output)

    def test_hidden_reasoning_not_reproduced(self):
        message={"author":{"role":"assistant"},"content":{"content_type":"thoughts",
                 "text":"nonpublic reasoning fixture"},"metadata":{}}
        self.assertNotIn("nonpublic reasoning fixture",render_message(message))

    def test_save_artifact_links_only_as_missing_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"conversations"
            folder=root/"0042_Fixture_aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
            folder.mkdir(parents=True)
            cid="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
            graph={"conversation_id":cid,"title":"Fixture","current_node":"n1",
                   "mapping":{"n1":{"parent":None,"message":{
                        "id":"n1","author":{"role":"tool","name":"container.exec"},
                        "content":{"content_type":"execution_output",
                                   "text":"Output: [PDF](sandbox:/mnt/data/report/sample.pdf)"},
                        "metadata":{}}}}}
            (folder/"raw_dag.json").write_text(json.dumps(graph),encoding="utf-8")
            (folder/"assets_manifest.json").write_text(
                json.dumps({"conversation_id":cid,"assets":{},"missing_asset_ids":[]}),
                encoding="utf-8")
            qa=Path(tmp)/"staging"
            result=build_one(cid,qa,source_root=root)
            saved=qa/cid
            self.assertEqual(result["generated_artifact_links"],1)
            ledger=json.loads((saved/"generated_artifacts_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(ledger["generated_artifacts"][0]["status"],"referenced_not_downloaded")
            self.assertFalse((saved/"artifacts"/"report"/"sample.pdf").exists())
            self.assertIn("report/sample.pdf",ledger["generated_artifacts"][0]["relative_path"])
            self.assertIn("sandbox:/mnt/data/report/sample.pdf",
                          (saved/"transcript_full.md").read_text(encoding="utf-8"))
            self.assertEqual(result["tool_entries_rendered"],1)
            self.assertTrue((folder/"raw_dag.json").is_file())

if __name__=="__main__":
    unittest.main(verbosity=2)
