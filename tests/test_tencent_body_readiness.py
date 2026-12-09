import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('body_patch', ROOT/'scripts/patch_tencent_body_readiness.py')
patcher = importlib.util.module_from_spec(spec);spec.loader.exec_module(patcher)
SOURCE = (ROOT/'tests/fixtures/tencent_body_readiness_reviewed.py').read_text()


class Page:
    def __init__(self, ready_after_ms):
        self.ready_after_ms = ready_after_ms
        self.wait_calls = [];self.writes = 0
    def wait_for_function(self, expression, timeout):
        self.wait_calls.append(timeout)
        if self.ready_after_ms is None or self.ready_after_ms > timeout:
            raise TimeoutError('editor not ready')
    def evaluate(self, expression, *args):
        if args:
            self.writes += 1
            return args[0]
        return {'monaco_editor_count': 1, 'monaco_model_count': 2,
                'article_body': 'must never enter diagnostics', 'cookie': 'private',
                'plain_textarea_count': 0}


class BodyReadinessTests(unittest.TestCase):
    def publisher(self, folder):
        ns = {};exec(patcher.patch_source(SOURCE), ns)
        publisher = ns['Publisher']();publisher.artifacts_dir = Path(folder)
        return publisher
    def test_slow_model_initialization_waits_on_same_page_without_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Page(25000)
            self.publisher(folder)._set_editor_body(page, 'approved body')
            self.assertEqual(page.wait_calls, [45000])
            self.assertEqual(page.writes, 1)
    def test_ambiguous_model_timeout_never_writes_and_records_counts_only(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Page(None)
            with self.assertRaisesRegex(RuntimeError, 'unique ready model; readiness='):
                self.publisher(folder)._set_editor_body(page, 'approved body')
            self.assertEqual(page.writes, 0)
            data = json.loads(next(Path(folder).glob('*.json')).read_text())
            self.assertEqual(data['monaco_model_count'], 2)
            self.assertNotIn('article_body', data);self.assertNotIn('cookie', data)
    def test_unique_selection_and_exact_readback_guards_remain_unchanged(self):
        patched = patcher.patch_source(SOURCE)
        original_find = SOURCE.split('find = r"""', 1)[1].split('"""', 1)[0]
        patched_find = patched.split('find = r"""', 1)[1].split('"""', 1)[0]
        self.assertEqual(original_find, patched_find)
        self.assertIn('if _normalize_editor_text(str(written)) != _normalize_editor_text(value):', patched)
        self.assertEqual(patcher.patch_source(patched), patched)
    def test_changed_anchor_refuses_patch(self):
        with self.assertRaises(ValueError):
            patcher.patch_source(SOURCE.replace('timeout=15000', 'timeout=16000'))


if __name__ == '__main__':unittest.main()
