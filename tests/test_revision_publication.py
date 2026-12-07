import contextlib
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result
p = module('revision_pipeline', ROOT / 'scripts/pipeline.py')
bridge = module('revision_bridge', ROOT / 'scripts/remote_bridge.py')


class RemoteRevisionGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.account = Path(self.tmp.name) / 'zhihu_c'
        self.account.mkdir()
        self.revision = self.account / 'revisions/2026-12-07-r1'
        self.sha = 'a' * 64

    def native(self, clicked=False, status='draft'):
        p.write_json(self.account / 'artifacts/remote-drafts/native.json', {'final_button_clicked': clicked, 'status': status})

    def prior(self, phase='draft'):
        p.write_json(self.account / 'bridge-state.json', {'sha256': self.sha, 'phase': phase})

    def test_known_preclick_zhihu_error_with_false_native_flag_can_be_revised(self):
        self.native();self.prior('committing')
        p.write_json(self.account / 'publish-draft.stderr', {'message':'Zhihu question search returned no selectable result'})
        bridge.assert_revision_eligible(self.account, self.revision, self.sha)

    def test_unknown_commit_without_specific_preclick_evidence_is_blocked(self):
        self.native();self.prior('committing')
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            bridge.assert_revision_eligible(self.account, self.revision, self.sha)

    def test_clicked_or_reviewing_receipts_are_blocked(self):
        self.prior()
        for clicked, status in [(True,'draft'),(False,'reviewing'),(False,'published'),(False,'publish_status_unknown')]:
            self.native(clicked,status)
            with self.subTest(clicked=clicked,status=status), self.assertRaisesRegex(ValueError, 'submitted or is uncertain'):
                bridge.assert_revision_eligible(self.account, self.revision, self.sha)

    def test_ambiguous_draft_creation_is_blocked(self):
        self.prior('creating_draft')
        with self.assertRaisesRegex(ValueError, 'not eligible'):
            bridge.assert_revision_eligible(self.account, self.revision, self.sha)

    def test_previous_hash_must_match(self):
        self.prior();self.native()
        with self.assertRaisesRegex(ValueError, 'Previous content hash'):
            bridge.assert_revision_eligible(self.account, self.revision, 'b'*64)

    def test_another_revision_with_state_is_blocked(self):
        self.prior();self.native()
        p.write_json(self.account / 'revisions/2026-12-07-r2/bridge-state.json', {'phase':'committing'})
        with self.assertRaisesRegex(ValueError, 'Another revision'):
            bridge.assert_revision_eligible(self.account, self.revision, self.sha)

    def test_failed_preparation_can_be_revised_without_altering_old_article(self):
        self.account = Path(self.tmp.name) / 'juejin_a';self.account.mkdir()
        old = {'title':'旧标题','body_markdown':'旧正文'}
        p.write_json(self.account / 'article.json', old)
        sha = p.digest('旧标题\n旧正文')
        self.revision = self.account / 'revisions/2026-12-07-r1'
        bridge.assert_revision_eligible(self.account, self.revision, sha)
        self.assertEqual(p.read_json(self.account / 'article.json'), old)
        self.assertFalse(self.revision.exists())


class TargetedRevisionPublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name);self.date='2026-12-06';self.batch='test-180000';self.revision='2026-12-07-r1'
        cfg=p.read_json(ROOT/'config/workflow.json');p.write_json(self.root/'config/workflow.json',cfg)
        sources={s:[{'sheet':s,'row':i+34,'source_key':f'{s}:{i}','title':f'源{i}'} for i in range(4)] for s in ['Sheet2','腾讯云']}
        plan,_=p.build_plan(self.date,{**cfg,'publish_slots':[self.batch]},sources,set(),test=True)
        self.day=self.root/'output'/self.date/self.batch;self.rev=self.day/'revisions'/self.revision
        values=[{'article_id':a['article_id'],'title':'完整修订文章标题'+str(i),'summary':'完整技术摘要。'*10,'body_markdown':('完整技术正文内容。'*180)+str(i),'replaces_content_sha256':'a'*64} for i,a in enumerate(plan['articles'])]
        validated=p.validate_articles(plan,values)
        self.ids=[a['article_id'] for a in validated if a['account_id'] in {'juejin_a','juejin_b','juejin_d','zhihu_c'}]
        p.write_json(self.rev/'plan.json',plan);p.write_json(self.rev/'articles.json',{'articles':values})
        self.manifest={'revision_id':self.revision,'batch_date':self.date,'batch':self.batch,'publication_authorized':True,'authorized_article_ids':self.ids,'approved_content_hashes':{a['article_id']:a['content_sha256'] for a in validated if a['article_id'] in self.ids}}
        p.write_json(self.rev/'revision-manifest.json',self.manifest)
        for aid in self.ids:p.write_json(self.day/'final-receipts'/(aid+'.json'),{'status':'failed','final_button_clicked':False})
        (self.root/'scripts').mkdir();(self.root/'scripts/remote_bridge.py').write_text('# offline mock')

    def test_only_authorized_four_are_sent_and_old_receipts_preserved(self):
        baseline={f.name:f.read_bytes() for f in (self.day/'final-receipts').glob('*.json')}
        payloads=[]
        def run(command,**kw):
            payload=json.loads(kw['input']);payloads.append(payload)
            return SimpleNamespace(returncode=0,stdout=json.dumps({'article_id':payload['article']['article_id'],'status':'reviewing'}))
        with patch.object(p,'ssh_files',return_value=contextlib.nullcontext(('key','known'))),patch.object(p,'ssh_command',return_value=['ssh']),patch.object(p.subprocess,'run',side_effect=run):
            result=p.publish(self.root,self.date,self.batch,True,self.batch,self.revision)
        self.assertEqual({x['article']['article_id'] for x in payloads},set(self.ids))
        self.assertEqual(len(result['receipts']),4)
        self.assertTrue(all(x['revision_id']==self.revision for x in payloads))
        self.assertEqual(len(list((self.rev/'receipts').glob('*.json'))),4)
        self.assertEqual({f.name:f.read_bytes() for f in (self.day/'final-receipts').glob('*.json')},baseline)

    def test_unapproved_revision_stops_before_network(self):
        self.manifest['publication_authorized']=False;p.write_json(self.rev/'revision-manifest.json',self.manifest)
        with patch.object(p.subprocess,'run') as run,self.assertRaisesRegex(ValueError,'authorization'):
            p.publish(self.root,self.date,self.batch,True,self.batch,self.revision)
        run.assert_not_called()

    def test_paused_account_is_skipped_while_other_authorized_accounts_continue(self):
        p.write_json(self.root/'config/account-pauses.json',{'accounts':{'juejin_a':{'publication_blocked':True,'reason':'本次文章审核未通过'}}})
        sent=[]
        def run(command,**kw):
            payload=json.loads(kw['input']);sent.append(payload['article']['account_id'])
            return SimpleNamespace(returncode=0,stdout=json.dumps({'article_id':payload['article']['article_id'],'status':'reviewing'}))
        with patch.object(p,'ssh_files',return_value=contextlib.nullcontext(('key','known'))),patch.object(p,'ssh_command',return_value=['ssh']),patch.object(p.subprocess,'run',side_effect=run):
            result=p.publish(self.root,self.date,self.batch,True,self.batch,self.revision)
        self.assertEqual(set(sent),{'juejin_b','juejin_d','zhihu_c'})
        self.assertEqual(len(result['receipts']),4)
        self.assertEqual(next(r for r in result['receipts'] if r['article_id'].endswith('A_juejin'))['status'],'account_paused')

    def test_changed_approved_content_hash_stops_before_network(self):
        self.manifest['approved_content_hashes'][self.ids[0]]='b'*64;p.write_json(self.rev/'revision-manifest.json',self.manifest)
        with patch.object(p.subprocess,'run') as run,self.assertRaisesRegex(ValueError,'approved hash'):
            p.publish(self.root,self.date,self.batch,True,self.batch,self.revision)
        run.assert_not_called()

    def test_local_unknown_submission_blocks_revision(self):
        p.write_json(self.day/'final-receipts'/(self.ids[0]+'.json'),{'status':'unknown','final_button_clicked':True})
        with patch.object(p.subprocess,'run') as run,self.assertRaisesRegex(ValueError,'query only'):
            p.publish(self.root,self.date,self.batch,True,self.batch,self.revision)
        run.assert_not_called()


if __name__=='__main__':unittest.main()
