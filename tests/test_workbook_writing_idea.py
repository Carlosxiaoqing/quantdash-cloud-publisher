import copy
import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import pipeline as p
import sync_source_usage as usage
import test_title_abstract_sources as ta
CASE_DATE=ta.CASE_DATE


class WorkbookIdeaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.book=self.root/'data/source_articles.xlsx'
        self.book.parent.mkdir()
        self.cfg=p.read_json(ROOT/'config/workflow.json')
        p.write_json(self.root/'data/legacy_usage.json',{'source_keys':[]})
        self.make_book()

    def make_book(self, header='文章思路', modes=None):
        wb=openpyxl.Workbook()
        wb.remove(wb.active)
        for sheet in ('腾讯云','Sheet2'):
            ws=wb.create_sheet(sheet)
            ws.append(['使用状态','文章标题',None,None,None,None,None,'来源标识',header,'输入模式'])
            for i in range(8):
                ws.append([None,f'{sheet}新主题{i}',None,None,None,None,None,'legacy-'+str(i),
                    '先说明接口实际输入和输出。\n再给出本地合成示例，核验单位、参数和不可用的范围。',
                    modes[i] if modes else None])
        wb.save(self.book)
        wb.close()

    def test_idea_header_multiline_no_fake_full_body_and_independent_routing(self):
        sources=p.load_sources(self.book)
        plan,inputs=p.build_plan(CASE_DATE,self.cfg,sources,set())
        self.assertEqual(len(plan['articles']),22)
        self.assertEqual(len(inputs),16)
        for a in plan['articles']:
            source=inputs[a['source_key']]
            self.assertEqual(source['writing_idea'],source['abstract'])
            self.assertFalse(p.MISSING_FULL_TEXT_FIELDS.intersection(source))
            self.assertTrue(source['capability_review_required'])
            self.assertEqual(a['source_sheet'],'腾讯云' if a['platform']=='tencent-cloud' else 'Sheet2')
            self.assertEqual(p.abstract_identity(source)['source_abstract_sha256'],p.digest(source['writing_idea']))
            self.assertIn('第'+str(source['row'])+'行',p.displayed_source(a))

    def test_legacy_header_never_guesses_from_short_text(self):
        self.make_book('原文全文_1')
        for rows in p.load_sources(self.book).values():
            self.assertTrue(all('body_markdown' in row and 'source_mode' not in row for row in rows))

    def test_mixed_workbook_has_explicit_per_row_mode(self):
        self.make_book('原文全文_1',['文章思路','参考全文']+['']*6)
        for rows in p.load_sources(self.book).values():
            self.assertEqual(rows[0]['input_type'],'workbook-writing-idea')
            self.assertIn('body_markdown',rows[1])
        self.make_book('文章思路',['参考全文']+['文章思路']*7)
        self.assertIn('body_markdown',p.load_sources(self.book)['腾讯云'][0])

    def test_unknown_mode_and_bare_title_are_rejected(self):
        self.make_book(modes=['猜测']+['']*7)
        with self.assertRaisesRegex(ValueError,'unknown input mode'):p.load_sources(self.book)
        self.make_book()
        wb=openpyxl.load_workbook(self.book)
        wb['腾讯云'].cell(2,9,'仅标题')
        wb.save(self.book)
        wb.close()
        with self.assertRaisesRegex(ValueError,'substantive writing idea'):p.load_sources(self.book)

    def test_provenance_cannot_impersonate_other_sheet_or_json(self):
        source=p.load_sources(self.book)['腾讯云'][0]
        bad=copy.deepcopy(source)
        bad['sheet']='Sheet2'
        with self.assertRaisesRegex(ValueError,'provenance'):p.abstract_identity(bad)
        bad=copy.deepcopy(source)
        bad['source_body_sha256']='fake'
        with self.assertRaises(ValueError):p.abstract_identity(bad)

    def test_usage_marks_unknown_and_changed_mode_title_without_rewriting_original(self):
        sources=p.load_sources(self.book)
        source=sources['腾讯云'][0]
        legacy_title=sources['Sheet2'][0]['title']
        article={'article_id':'unknown-article','source_key':source['source_key'],
            'source_title':source['title'],'account_id':'tencent_a'}
        p.write_json(self.root/'output/2026-12-15/plan.json',{'articles':[article,
            {'article_id':'old-mode','source_key':'old-mode-key','source_title':legacy_title,'account_id':'csdn_a'}]})
        p.write_json(self.root/'output/2026-12-15/final-receipts/unknown-article.json',{'status':'unknown'})
        original=self.book.read_bytes()
        marked=self.root/'output/marked.xlsx'
        usage.sync(self.root,marked)
        rows=p.read_json(self.root/'data/source_usage.json')['records']
        current=next(r for r in rows if r['source_key']==source['source_key'])
        self.assertTrue(current['used'])
        self.assertEqual(current['articles'][0]['publication_status'],'unknown')
        self.assertNotIn('source_body_sha256',current)
        same=next(r for r in rows if r['title']==legacy_title)
        self.assertFalse(same['eligible_for_new_topic'])
        self.assertIn('same_title_already_used',same['usage_reasons'])
        self.assertEqual(self.book.read_bytes(),original)

    def test_supplement_intake_in_ledger_and_reserved_title_is_marked(self):
        supplement=self.root/'data/title_abstract_sources.json'
        p.write_json(supplement,p.read_json(ROOT/'data/title_abstract_sources.json'))
        source=p.load_abstract_sources(supplement,CASE_DATE)[0]
        p.write_json(self.root/'output/2026-12-15/plan.json',{'articles':[
            {'article_id':'reserved','source_key':source['source_key'],'source_title':source['title'],'account_id':'csdn_a'}]})
        usage.sync(self.root,self.root/'output/marked.xlsx')
        rows=p.read_json(self.root/'data/source_usage.json')['records']
        self.assertEqual(len(rows),25)
        current=next(r for r in rows if r.get('source_idea_id')==source['id'])
        self.assertTrue(current['used'])
        self.assertEqual(current['articles'][0]['article_status'],'reserved')
        self.assertFalse(p.MISSING_FULL_TEXT_FIELDS.intersection(current))
        self.assertIn('补充:A01',(self.root/'data/SOURCE-USAGE.md').read_text())

    def test_capability_claims_need_verified_approved_reference_and_location(self):
        source=p.load_sources(self.book)['Sheet2'][0]
        meta={'abstract_coverage':{k:'隔离测试中的实际覆盖说明' for k in p.TITLE_ABSTRACT_COVERAGE},
              'evidence_scope_reviewed':True,'unsupported_claims_reviewed':True}
        with self.assertRaisesRegex(ValueError,'capability evidence'):p.abstract_review_evidence(source,meta)
        good={'reference_url':source['references'][0],'status':'verified',
            'claim':'隔离测试中的能力声明核验','location':'文档具体章节与函数签名位置','verification_notes':'这是验证字段完整性的测试夹具，不是线上能力证明。'}
        for field,value in [('status','unverified'),('reference_url','https://fake.example/'),('location','')]:
            bad={**good,field:value}
            with self.subTest(field=field),self.assertRaises(ValueError):
                p.abstract_review_evidence(source,{**meta,'capability_evidence':[bad]})
        reviewed=p.abstract_review_evidence(source,{**meta,'capability_evidence':[good]})
        self.assertEqual(reviewed['capability_evidence'],[good])

    def test_published_sdk_evidence_is_scoped_to_the_versioned_quantdash_project(self):
        source=p.read_json(ROOT/'data/title_abstract_sources.json')['records'][0]
        source['references'].append('https://pypi.org/project/quantdash/0.1.0/')
        p.abstract_identity(source)
        for url in ('https://pypi.org/project/other/0.1.0/', 'https://pypi.org/project/quantdash/',
                    'https://pypi.org.evil.example/project/quantdash/0.1.0/'):
            bad=copy.deepcopy(source)
            bad['references'][-1]=url
            with self.subTest(url=url),self.assertRaisesRegex(ValueError,'allowlist'):
                p.abstract_identity(bad)

    def test_sdk_notice_evidence_allows_only_the_exact_official_file(self):
        source=p.read_json(ROOT/'data/title_abstract_sources.json')['records'][0]
        source['references']=['https://github.com/quantdash-net/QuantDash/blob/main/SDK-NOTICE.md']
        p.abstract_identity(source)
        for url in ('https://github.com/quantdash-net/QuantDash/blob/main/README.md',
                    'https://github.com/other/QuantDash/blob/main/SDK-NOTICE.md',
                    'https://github.com.evil.example/quantdash-net/QuantDash/blob/main/SDK-NOTICE.md',
                    'https://github.com/quantdash-net/QuantDash/blob/main/SDK-NOTICE.md?raw=1'):
            bad=copy.deepcopy(source)
            bad['references']=[url]
            with self.subTest(url=url),self.assertRaisesRegex(ValueError,'allowlist'):
                p.abstract_identity(bad)

    def test_legacy_idea_reviews_keep_their_original_shape(self):
        source=p.read_json(ROOT/'data/title_abstract_sources.json')['records'][0]
        source.pop('capability_review_required')
        meta={'abstract_coverage':{k:'隔离测试中的实际覆盖说明' for k in p.TITLE_ABSTRACT_COVERAGE},
              'evidence_scope_reviewed':True,'unsupported_claims_reviewed':True}
        reviewed=p.abstract_review_evidence(source,meta)
        self.assertNotIn('capability_evidence',reviewed)
        self.assertFalse(p.MISSING_FULL_TEXT_FIELDS.intersection(reviewed))

    def test_workbook_idea_full_checkpoint_preserves_output_and_binds_provenance(self):
        fixture=ta.TitleAbstractTests(methodName='test_checkpoint_render_reference_boundary_and_old_output_shape')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        day,_=fixture.one_renderable_source()
        source=p.load_sources(self.book)['腾讯云'][0]
        plan=p.read_json(day/'plan.json')
        a=plan['articles'][0]
        a.update(platform='tencent-cloud',account_id='tencent_a',source_key=source['source_key'],
            source_row=source['row'],source_sheet=source['sheet'],source_title=source['title'],
            source_idea_id=source['id'],source_document=source['source_document'],source_line=source['source_line'])
        p.write_json(day/'plan.json',plan)
        p.write_json(day/'inputs.json',{source['source_key']:source})
        meta=p.read_json(day/'editorial-input.json')
        meta['1300_A_csdn']['capability_evidence'][0]['reference_url']=source['references'][1]
        p.write_json(day/'editorial-input.json',meta)
        import checkpoint_content
        checkpoint_content.checkpoint(fixture.root,CASE_DATE)
        joined=(day/'articles.md').read_text()
        for label in ('标题：','摘要：','正文：','**一句话回答：**','**Q：1.','**A：**'):
            self.assertIn(label,joined)
        self.assertIn('来源：腾讯云 第2行',joined)
        self.assertNotIn('source_mode',joined)
        plan['articles'][0]['source_row']=3
        p.write_json(day/'plan.json',plan)
        with self.assertRaisesRegex(ValueError,'provenance differ'):p.render(fixture.root,CASE_DATE)
