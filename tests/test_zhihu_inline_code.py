import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('inline_patch',ROOT/'scripts/patch_zhihu_inline_code.py')
patcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(patcher)
SOURCE=(ROOT/'tests/fixtures/zhihu_normalizer_reviewed.py').read_text()


class InlineCodeTests(unittest.TestCase):
    def setUp(self):
        self.patched=patcher.patch_source(SOURCE)
        self.ns={}
        exec(compile(self.patched,'reviewed-normalizer','exec'),self.ns)

    def test_sql_wildcards_are_preserved(self):
        markdown="执行 `SELECT * FROM 'data/*.parquet'`。"
        plain="执行 SELECT * FROM 'data/*.parquet'。"
        self.assertTrue(self.ns['_zhihu_body_matches_markdown'](plain,markdown))

    def test_missing_operator_is_still_rejected(self):
        self.assertFalse(self.ns['_zhihu_body_matches_markdown']('计算 a b','计算 `a * b`'))

    def test_literal_pipe_and_emphasis_are_distinct(self):
        value='**说明：** `a|b` 与 `x**2`'
        self.assertEqual(self.ns['_markdown_to_zhihu_plain'](value),'说明： a|b 与 x**2')

    def test_fenced_code_is_unchanged(self):
        self.assertEqual(self.ns['_markdown_to_zhihu_plain']('```python\nx = a * b\n```'),'x = a * b')

    def test_content_loss_is_not_tolerated(self):
        self.assertFalse(self.ns['_zhihu_body_matches_markdown']('说明 查询数据','说明 查询数据并核对日期'))

    def test_patch_is_idempotent(self):
        self.assertEqual(patcher.patch_source(self.patched),self.patched)

    def test_anchor_change_stops_patch(self):
        changed=SOURCE.replace('line = re.sub(r"!','line = re.sub(r"changed!',1)
        with self.assertRaisesRegex(ValueError,'anchors changed'):
            patcher.patch_source(changed)

    def test_tencent_literal_multiplication_is_preserved(self):
        source=(ROOT/'tests/fixtures/tencent_normalizer_reviewed.py').read_text()
        ns={};exec(patcher.patch_source(source,'_markdown_to_tencent_plain'),ns)
        self.assertEqual(ns['_markdown_to_tencent_plain']('数量除以 `2*N`。'),'数量除以 2*N。')
        self.assertNotEqual(ns['_markdown_to_tencent_plain']('数量除以 `2*N`。'),'数量除以 2N。')
