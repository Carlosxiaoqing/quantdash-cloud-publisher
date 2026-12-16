import copy
import sys
import tempfile
import unittest
from pathlib import Path
import shutil
import openpyxl

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import pipeline as p
import checkpoint_content

CASE_DATE='2026-12-16'
ROLLUP='data/title_abstract_sources.json'


class TitleAbstractTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.raw=p.read_json(ROOT/ROLLUP)
        self.file=self.root/ROLLUP
        p.write_json(self.file,self.raw)

    def test_date_scope_exact_content_and_no_fabricated_reference(self):
        self.assertEqual(p.load_abstract_sources(self.file,'2026-12-15'),[])
        eligible=p.load_abstract_sources(self.file,CASE_DATE)
        self.assertEqual([r['id'] for r in eligible],['A01','A03','A04','A05','A06','A07','A09','A10','A11'])
        for r in eligible:
            ident=p.abstract_identity(r)
            self.assertEqual(ident['source_abstract_sha256'],p.digest(r['abstract']))
            self.assertIsNone(r['row'])
            self.assertEqual(r['sheet'],'Sheet2')
            self.assertFalse(p.MISSING_FULL_TEXT_FIELDS.intersection(r))
            self.assertEqual(r['reference_article_status'],'missing')

    def test_history_and_same_title_are_never_reused(self):
        current=p.load_abstract_sources(self.file,CASE_DATE)[0]
        future_plan=self.root/'output/2026-12-17/plan.json'
        preview=self.root/'output/2026-12-18/preview/plan.json'
        p.write_json(future_plan,{'articles':[{'source_key':'different-hash','source_title':current['title'].swapcase()}]})
        p.write_json(preview,{'articles':[{'source_key':'not-reserved','source_title':self.raw['records'][1]['title']}]})
        keys,titles=p.collect_source_usage(self.root,{'source_keys':[]})
        self.assertEqual(keys,{'different-hash'})
        pending=p.load_abstract_sources(self.file,'2026-12-18',titles)
        self.assertNotIn(current['id'],{r['id'] for r in pending})
        self.assertIn(self.raw['records'][1]['id'],{r['id'] for r in pending})

    def test_tampered_abstract_spoofed_body_or_unauthorized_platform_fail_closed(self):
        for mode in ('abstract','body','platform','reference'):
            v=copy.deepcopy(self.raw)
            sample=v['records'][0]
            if mode=='abstract':sample['abstract']+='另一份未经审核的摘要'
            if mode=='body':sample['body_markdown']=sample['abstract']
            if mode=='platform':sample['platforms']=['tencent-cloud']
            if mode=='reference':sample['references']=['https://unapproved.example/']
            p.write_json(self.file,v)
            with self.subTest(mode=mode),self.assertRaises(ValueError):
                p.load_abstract_sources(self.file,CASE_DATE)

    def test_real_history_preview_keeps_22_and_tencent_original(self):
        for rel in ('data/source_articles.xlsx','data/legacy_usage.json','data/source_usage.json','config/workflow.json'):
            target=self.root/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/rel,target)
        # This regression covers the pre-intake workbook at the historical
        # cutoff. Later appended topics must not invalidate its exhaustion case.
        book = openpyxl.load_workbook(self.root/'data/source_articles.xlsx')
        for name, last_row in (('腾讯云', 170), ('Sheet2', 191)):
            sheet = book[name]
            if sheet.max_row > last_row:
                sheet.delete_rows(last_row + 1, sheet.max_row - last_row)
        book.save(self.root/'data/source_articles.xlsx')
        book.close()
        for f in (ROOT/'output').rglob('plan.json'):
            if 'preview' in f.relative_to(ROOT).parts or f.relative_to(ROOT/'output').parts[0] >= CASE_DATE:
                continue
            to=self.root/f.relative_to(ROOT)
            to.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(f,to)
        # Keep the historical cutoff stable after today's topics are reserved.
        (self.root/'data/source_usage.json').unlink()
        before=(self.root/'data/source_articles.xlsx').read_bytes()
        out=p.prepare(self.root,CASE_DATE,preview=True)
        day=self.root/'output'/CASE_DATE
        self.assertEqual(out['status'],'preview_only')
        self.assertEqual((out['articles'],out['source_records']),(22,16))
        plan=p.read_json(day/'preview/plan.json')
        inputs=p.read_json(day/'preview/inputs.json')
        new=[v for v in inputs.values() if v.get('source_mode')==p.TITLE_ABSTRACT_MODE]
        self.assertEqual(len(new),8)
        self.assertEqual(len({v['source_key'] for v in new}),8)
        self.assertFalse((day/'plan.json').exists())
        self.assertEqual((self.root/'data/source_articles.xlsx').read_bytes(),before)
        for item in plan['articles']:
            v=inputs[item['source_key']]
            if item['platform']=='tencent-cloud':
                self.assertIn('body_markdown',v)
                self.assertEqual(v['sheet'],'腾讯云')
            else:
                self.assertIn(item['platform'],('csdn','zhihu'))
                self.assertEqual(v['source_mode'],p.TITLE_ABSTRACT_MODE)
        p.prepare(self.root,CASE_DATE)
        with self.assertRaisesRegex(ValueError,'Sheet2: only 1 eligible sources'):
            p.prepare(self.root,'2026-12-17',preview=True)

    def one_renderable_source(self):
        day=self.root/'output'/CASE_DATE
        source=p.load_abstract_sources(self.file,CASE_DATE)[0]
        aid=CASE_DATE+'_1300_A_csdn'
        article={'article_id':aid,'group':'A','slot':'13:00','platform':'csdn','account_id':'csdn_a',
                 'source_key':source['source_key'],'source_row':None,'source_sheet':'Sheet2',
                 'source_title':source['title'],'source_mode':p.TITLE_ABSTRACT_MODE,'source_idea_id':source['id'],
                 'source_document':source['source_document'],'source_line':source['source_line']}
        p.write_json(self.root/'config/workflow.json',{'content_quality':{'required_from':'2026-12-07','standard':'full-source-r1'}})
        p.write_json(day/'plan.json',{'date':CASE_DATE,'kind':'daily','expected_articles':1,'articles':[article]})
        p.write_json(day/'inputs.json',{source['source_key']:source})
        p.write_json(day/'editorial-input.json',{'1300_A_csdn':{
            'summary':'这是一个隔离测试夹具，不是待发布稿件。它用于验证标题摘要模式的渲染合同。',
            'editorial_status':'passed','coverage':['流程','例子','技术范围'],'technical_notes':'静态检查夹具',
            'abstract_coverage':{k:'夹具仅测试静态审稿协议' for k in p.TITLE_ABSTRACT_COVERAGE},
            'evidence_scope_reviewed':True,'unsupported_claims_reviewed':True,
            'capability_evidence':[{'reference_url':source['references'][0], 'status':'verified',
                'claim':'隔离夹具中的能力边界说明', 'location':'隔离测试预置的文档段落位置',
                'verification_notes':'此记录只用于校验审稿字段，不表示运行了真实接口。'}]}})
        sections=['**一句话回答：** 先用离线示例核对日线兼容范围。',
                  '## 1. 本地验收\n\n'+('这是隔离的测试夹具，校验内容结构、示例和限制。' * 55),
                  '## 2. 技术边界\n\n适配器仅支持单股日线，不支持快照。\n\n```python\nassert 1 + 1 == 2\n```',
                  '## 3. FAQ\n\n**Q：1. 需要密钥吗？**\n\n**A：** 不需要。\n\n**Q：2. 有上游数据吗？**\n\n**A：** 合成夹具没有。',
                  '## 4. 小结\n\n外部接口没有调用。','## 5. 参考\n\n- [公开技术文档]('+source['references'][0]+')']
        sample=(day/'manuscripts/1300_A_csdn.md')
        sample.parent.mkdir(exist_ok=True)
        sample.write_text('# 标题摘要输入离线验收夹具\n\n'+'\n\n'.join(sections)+'\n')
        return day, source

    def test_checkpoint_render_reference_boundary_and_old_output_shape(self):
        day, source=self.one_renderable_source()
        result=checkpoint_content.checkpoint(self.root,CASE_DATE)
        self.assertEqual(result['status'],'complete')
        v=p.read_json(day/'quality-review.json')['reviews'][0]
        self.assertEqual(v['review_standard'],p.TITLE_ABSTRACT_STANDARD)
        self.assertFalse(p.MISSING_FULL_TEXT_FIELDS.intersection(v))
        joined=(day/'articles.md').read_text()
        self.assertIn('来源：Sheet2 补充选题 idea.md A01',joined)
        for label in ('标题：','摘要：','正文：'):
            self.assertIn(label,joined)
        self.assertNotIn('第None行',joined)

    def test_stale_digest_missing_coverage_and_forged_reference_are_blocked(self):
        for mode in ('digest','coverage','reference','faq'):
            with self.subTest(mode=mode):
                day, source=self.one_renderable_source()
                checkpoint_content.checkpoint(self.root,CASE_DATE)
                report=p.read_json(day/'quality-review.json')
                articles=p.read_json(day/'articles.json')
                if mode in ('digest','coverage'):
                    row=report['reviews'][0]
                    row['source_abstract_sha256' if mode=='digest' else 'abstract_coverage']=None
                else:
                    a=articles['articles'][0]
                    a['body_markdown']=(a['body_markdown'].replace(source['references'][0],'https://fake.example/')
                        if mode=='reference' else a['body_markdown'].replace('**Q：2.','**Q：3.'))
                    report['reviews'][0]['content_sha256']=p.digest(a['title']+'\n'+a['body_markdown'])
                    p.write_json(day/'articles.json',articles)
                p.write_json(day/'quality-review.json',report)
                with self.assertRaises(ValueError):p.render(self.root,CASE_DATE)

