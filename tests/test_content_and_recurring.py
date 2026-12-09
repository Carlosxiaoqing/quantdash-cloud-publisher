import contextlib
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('quality_pipeline', ROOT / 'scripts/pipeline.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class ContentReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.day = self.root / 'output/2026-12-07/test-190000'
        actual = ROOT / 'output/2026-12-07/test-190000'
        for name in ('inputs.json', 'quality-review.json'):
            p.write_json(self.day / name, p.read_json(actual / name))
        p.write_json(self.root / 'config/workflow.json', {'content_quality': {
            'required_from': '2026-12-07', 'standard': 'full-source-r1'}})
        self.articles = p.read_json(actual / 'validated.json')['articles']

    def test_complete_hash_bound_review_passes(self):
        p.verify_content_review(self.root, self.day, '2026-12-07', self.articles)

    def test_changed_content_cannot_reuse_review(self):
        changed = copy.deepcopy(self.articles)
        changed[0]['content_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'stale editorial'):
            p.verify_content_review(self.root, self.day, '2026-12-07', changed)

    def test_missing_review_stops_before_dispatch(self):
        report = p.read_json(self.day / 'quality-review.json')
        report['reviews'].pop()
        p.write_json(self.day / 'quality-review.json', report)
        with self.assertRaisesRegex(ValueError, 'every article'):
            p.verify_content_review(self.root, self.day, '2026-12-07', self.articles)

    def test_faq_loss_rejected_even_if_new_hash_is_recorded(self):
        changed = copy.deepcopy(self.articles)
        changed[0]['body_markdown'] = changed[0]['body_markdown'].replace('**Q：1.', '**问题：1.', 1)
        changed[0]['content_sha256'] = p.digest(changed[0]['title'] + '\n' + changed[0]['body_markdown'])
        report = p.read_json(self.day / 'quality-review.json')
        report['reviews'][0]['content_sha256'] = changed[0]['content_sha256']
        p.write_json(self.day / 'quality-review.json', report)
        with self.assertRaisesRegex(ValueError, 'FAQ coverage'):
            p.verify_content_review(self.root, self.day, '2026-12-07', changed)


class RecurringScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cfg = p.read_json(ROOT / 'config/workflow.json')
        self.cfg['content_quality'] = {}  # Isolate authorization tests from editorial tests.
        self.date = '2026-12-09'
        sources = {s: [{'source_key':f'{s}:{i}', 'row':i+42, 'sheet':s, 'title':f'{s}源{i}'}
                       for i in range(8)] for s in ('Sheet2','腾讯云')}
        self.plan, _ = p.build_plan(self.date, self.cfg, sources, set())
        values = [{'article_id':a['article_id'], 'title':'完整文章技术标题'+str(i),
                   'summary':'技术说明摘要', 'body_markdown':'完整技术正文内容。'*170+str(i)}
                  for i,a in enumerate(self.plan['articles'])]
        self.day = self.root / 'output' / self.date
        p.write_json(self.day / 'plan.json',self.plan)
        p.write_json(self.day / 'articles.json',{'articles':values})
        self.save()
        (self.root / 'scripts').mkdir()
        (self.root / 'scripts/remote_bridge.py').write_text('# offline mock')

    def save(self):
        p.write_json(self.root / 'config/workflow.json',self.cfg)

    def test_exact_authorized_daily_scope_can_commit_with_general_production_off(self):
        self.assertIs(self.cfg['production_enabled'],False)
        def run(command,**kw):
            payload=json.loads(kw['input'])
            return SimpleNamespace(returncode=0,stdout=json.dumps({'article_id':payload['article']['article_id'],'status':'reviewing'}))
        with patch.object(p,'ssh_files',return_value=contextlib.nullcontext(('key','known'))),patch.object(p,'ssh_command',return_value=['ssh']),patch.object(p.subprocess,'run',side_effect=run) as dispatch:
            result=p.publish(self.root,self.date,'13:00',True)
        self.assertEqual(dispatch.call_count,11)
        self.assertEqual(len(result['receipts']),11)

    def test_scope_drift_removes_recurring_exception(self):
        self.cfg['groups']['D'].append('zhihu')
        self.save()
        with patch.object(p.subprocess,'run') as dispatch,self.assertRaisesRegex(ValueError,'production_enabled'):
            p.publish(self.root,self.date,'13:00',True)
        dispatch.assert_not_called()

    def test_subset_dispatch_keeps_pause_gate_and_only_sends_selected_active_article(self):
        aid = self.plan['articles'][0]['article_id']
        paused = next(a['article_id'] for a in self.plan['articles']
                      if a['slot'] == '13:00' and a['account_id'] == 'zhihu_a')
        p.write_json(self.root/'config/account-pauses.json',
                     {'accounts': {'zhihu_a': {'publication_blocked': True}}})
        def run(command, **kw):
            payload = json.loads(kw['input'])
            self.assertEqual(payload['article']['article_id'], aid)
            self.assertIs(payload['commit'], True)
            return SimpleNamespace(returncode=0, stdout=json.dumps(
                {'article_id': aid, 'status': 'reviewing'}))
        with patch.object(p, 'ssh_files', return_value=contextlib.nullcontext(('key', 'known'))), \
                patch.object(p, 'ssh_command', return_value=['ssh']), \
                patch.object(p.subprocess, 'run', side_effect=run) as dispatch:
            result = p.publish(self.root, self.date, '13:00', True, article_ids=[aid, paused])
        self.assertEqual(dispatch.call_count, 1)
        self.assertEqual({r['status'] for r in result['receipts']}, {'reviewing', 'account_paused'})

    def test_subset_cannot_hide_an_invalid_account_elsewhere_in_daily_plan(self):
        aid = self.plan['articles'][0]['article_id']
        self.plan['articles'][-1]['account_id'] = 'csdn_a'
        p.write_json(self.day/'plan.json', self.plan)
        with patch.object(p.subprocess, 'run') as dispatch, \
                self.assertRaisesRegex(ValueError, 'exact recurring'):
            p.publish(self.root, self.date, '13:00', True, article_ids=[aid])
        dispatch.assert_not_called()

    def test_cutover_still_required_for_recurring_authorization(self):
        self.cfg['legacy_schedules_cut_over']=False
        self.save()
        with patch.object(p.subprocess,'run') as dispatch,self.assertRaisesRegex(ValueError,'legacy_schedules_cut_over'):
            p.publish(self.root,self.date,'13:00',True)
        dispatch.assert_not_called()

    def test_wrong_account_in_plan_is_blocked_before_network(self):
        self.plan['articles'][0]['account_id']='csdn_d'
        p.write_json(self.day/'plan.json',self.plan)
        with patch.object(p.subprocess,'run') as dispatch,self.assertRaisesRegex(ValueError,'exact recurring'):
            p.publish(self.root,self.date,'13:00',True)
        dispatch.assert_not_called()
