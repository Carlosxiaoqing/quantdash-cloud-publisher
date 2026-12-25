"""Offline checks only. No browser, network, or real submission."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import morning_20261226 as morning
import remote_bridge as bridge


class TemporaryBatch(unittest.TestCase):
    def test_ordinary_preflight_requires_false_click_flag(self):
        aid = "2026-12-26_test-080000_A_csdn"
        receipt = dict(article_id=aid, status="ready_to_publish", result={})
        self.assertFalse(morning.ready(aid, receipt))
        for flag in (True, None, False):
            receipt["result"]["final_button_clicked"] = flag
            self.assertEqual(morning.ready(aid, receipt), flag is False)
        self.assertFalse(morning.ready(aid+"x", receipt))

    def test_zhihu_verification(self):
        for platform in ("zhihu", "csdn", "tencent-cloud"):
            aid = "2026-12-26_test-090000_B_"+platform
            for ok in (True, False):
                entry = dict(article_id=aid, status="publish_controls_validated",
                             result=dict(final_button_clicked=False,
                                         publish_session_settings_verified=ok))
                self.assertEqual(morning.ready(aid, entry), platform == "zhihu" and ok)

    def test_no_recreation_after_missing_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            root = base/"account"
            bridge.guard_morning_draft(base, root, {}, False, "content")
            with self.assertRaises(ValueError):
                bridge.guard_morning_draft(base, root, {}, True, "content")
            root.mkdir()
            with self.assertRaises(ValueError):
                bridge.guard_morning_draft(base, root, {}, False, "content")

    def test_one_draft_only_with_matching_content(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sys, "path", sys.path.copy()):
            base = Path(folder)
            root = base/"account"
            file = root/"artifacts/remote-drafts/one.json"
            file.parent.mkdir(parents=True)
            native = dict(status="draft", final_button_clicked=False, local_file="demo",
                          sha256="prepared", edit_url="example")
            sha = hashlib.sha256(b"title\nbody").hexdigest()
            state = dict(phase="draft", sha256=sha, prepared=dict(sha256="prepared"),
                         draft=dict(receipt_file=str(file), edit_url="example"))
            parsed = SimpleNamespace(title="title", body_markdown="body")
            module = SimpleNamespace(read_article_file=lambda path: parsed)
            with patch.dict(sys.modules, {"article_publisher.artifacts": module}):
                file.write_text(json.dumps(native))
                bridge.guard_morning_draft(base, root, state, True, sha)
                parsed.body_markdown = "modified"
                with self.assertRaises(ValueError):
                    bridge.guard_morning_draft(base, root, state, True, sha)
                parsed.body_markdown = "body"
                for change in (dict(status="failed"), dict(final_button_clicked=True),
                               dict(sha256="other"), dict(edit_url="wrong")):
                    file.write_text(json.dumps({**native, **change}))
                    with self.assertRaises(ValueError):
                        bridge.guard_morning_draft(base, root, state, True, sha)
                file.write_text(json.dumps(native))
                file.with_name("two.json").write_text(json.dumps(native))
                with self.assertRaises(ValueError):
                    bridge.guard_morning_draft(base, root, state, True, sha)
