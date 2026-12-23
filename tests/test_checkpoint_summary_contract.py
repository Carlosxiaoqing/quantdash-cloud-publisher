import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import checkpoint_content as checkpoint


class SummaryContract(unittest.TestCase):
    def batch(self, root, summary):
        day = root / 'output/2026-12-24'
        (day / 'manuscripts').mkdir(parents=True)
        article = {'article_id': '2026-12-24_1300_A_csdn', 'title': '标题',
                   'summary': summary, 'body_markdown': '正文'}
        plan = {'expected_articles': 1, 'articles': [article]}
        for name, data in [('plan.json', plan), ('inputs.json', {}),
                           ('editorial-input.json', {'1300_A_csdn': {'summary': summary}})]:
            (day / name).write_text(json.dumps(data))
        (day / 'manuscripts/1300_A_csdn.md').write_text('# 标题\n\n正文\n')
        return day, article

    def test_unsigned_short_summary_rejected_before_links_or_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            day, _ = self.batch(root, '摘' * 29)
            before = {p: p.read_bytes() for p in day.rglob('*') if p.is_file()}
            with patch.object(checkpoint.lab_health, 'recent_report') as health, \
                    patch.object(checkpoint.skill_links, 'snapshot') as skills:
                with self.assertRaisesRegex(ValueError, 'summary must contain at least 30'):
                    checkpoint.checkpoint(root, '2026-12-24')
                health.assert_not_called()
                skills.assert_not_called()
            self.assertEqual(before, {p: p.read_bytes() for p in day.rglob('*') if p.is_file()})

    def test_archived_short_summary_is_verified_without_rewrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            day, article = self.batch(root, '历史短摘要')
            for name in ['articles.json', 'validated.json']:
                (day / name).write_text(json.dumps({'articles': [article]}))
            before = {p: p.read_bytes() for p in day.rglob('*') if p.is_file()}
            with patch.object(checkpoint.p, 'validate_articles', return_value=[article]), \
                    patch.object(checkpoint.p, 'verify_content_review') as verify, \
                    patch.object(checkpoint.lab_health, 'recent_report') as health, \
                    patch.object(checkpoint.skill_links, 'snapshot') as skills:
                self.assertTrue(checkpoint.checkpoint(root, '2026-12-24')['archived'])
                verify.assert_called_once()
                health.assert_not_called()
                skills.assert_not_called()
            self.assertEqual(before, {p: p.read_bytes() for p in day.rglob('*') if p.is_file()})
