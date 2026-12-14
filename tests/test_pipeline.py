import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pipeline', ROOT / 'scripts/pipeline.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.cfg = p.read_json(ROOT / 'config/workflow.json')
        self.sources = {s: [{'sheet': s, 'row': n + 2, 'source_key': f'{s}:h{n}',
                            'source_sha256': f'h{n}', 'body_sha256': f'b{n}',
                            'title': f'{s}标题{n}', 'body_markdown': f'原始内容{n}'} for n in range(20)]
                        for s in ('腾讯云', 'Sheet2')}
        self.plan, self.inputs = p.build_plan('2026-12-07', self.cfg, self.sources, set())

    def articles(self):
        return {'articles': [{'article_id': a['article_id'], 'title': '数据校验完整技术文章' + str(i),
                               'summary': '这份摘要介绍技术任务、实现步骤、代码输入与输出、数据处理口径及实际使用边界，供读者判断文章是否适合当前研究或工程需求。', 'body_markdown': ('完整技术说明。' * 170) + str(i)}
                              for i, a in enumerate(self.plan['articles'])]}

    def test_counts_and_disabled_accounts(self):
        self.assertEqual(len(self.plan['articles']), 22)
        self.assertEqual(len(self.inputs), 16)
        ids = {a['account_id'] for a in self.plan['articles']}
        self.assertNotIn('juejin_c', ids)
        self.assertNotIn('zhihu_d', ids)
        self.assertFalse(any(x.startswith('juejin_') for x in ids))
        for slot in ('13:00', '15:00'):
            self.assertEqual(sum(a['slot'] == slot for a in self.plan['articles']), 11)

    def test_publication_selection_preserves_order_and_excludes_failed_account(self):
        articles = self.plan['articles']
        selected_ids = [a['article_id'] for a in articles
                        if a['slot'] == '13:00' and a['account_id'] != 'tencent_c']
        selected = p.select_publication_articles(articles, '13:00', list(reversed(selected_ids)))
        self.assertEqual([a['article_id'] for a in selected], selected_ids)
        self.assertFalse(any(a['account_id'] == 'tencent_c' for a in selected))
        # The paused account is still subject to publish's existing pause gate.
        self.assertTrue(any(a['account_id'] == 'zhihu_a' for a in selected))

    def test_publication_selection_rejects_cross_slot_unknown_empty_and_duplicate(self):
        articles = self.plan['articles']
        aid = articles[0]['article_id']
        other_slot = next(a['article_id'] for a in articles if a['slot'] == '15:00')
        for selected in ([], [aid, aid], [other_slot], ['outside_authorization']):
            with self.subTest(selected=selected), self.assertRaises(ValueError):
                p.select_publication_articles(articles, '13:00', selected)

    def test_shared_source_and_tencent_separation(self):
        batch = [a for a in self.plan['articles'] if a['group'] == 'A' and a['slot'] == '13:00']
        self.assertEqual(len({a['source_key'] for a in batch if a['platform'] != 'tencent-cloud'}), 1)
        self.assertTrue(next(a for a in batch if a['platform'] == 'tencent-cloud')['source_key'].startswith('腾讯云:'))

    def test_one_time_batch_is_four_groups_eleven_articles(self):
        cfg = {**self.cfg, 'publish_slots': ['test-180000']}
        plan, inputs = p.build_plan('2026-12-06', cfg, self.sources, set(), test=True)
        self.assertEqual(len(plan['articles']), 11)
        self.assertEqual(len(inputs), 8)
        value = self.articles()['articles'][:11]
        for a, expected in zip(value, plan['articles']):
            a['article_id'] = expected['article_id']
        self.assertEqual(len(p.validate_articles(plan, value)), 11)

    def test_disabled_platform_is_excluded_even_from_stale_group_configuration(self):
        cfg = copy.deepcopy(self.cfg)
        for platforms in cfg['groups'].values():
            platforms.append('juejin')
        plan, _ = p.build_plan('2026-12-07', cfg, self.sources, set())
        self.assertEqual(len(plan['articles']), 22)
        self.assertFalse(any(a['platform'] == 'juejin' for a in plan['articles']))

    def test_test_batch_sources_are_reserved_and_preview_is_not(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            p.write_json(root / 'output/2026-12-06/test-180000/plan.json', self.plan)
            p.write_json(root / 'output/2026-12-07/preview/plan.json', {'articles': [{'source_key': 'unused-preview'}]})
            used = p.collect_used(root, {'source_keys': []})
            self.assertIn('Sheet2:h0', used)
            self.assertNotIn('unused-preview', used)

    def test_used_and_duplicate_source_exclusion(self):
        self.sources['Sheet2'].insert(1, copy.deepcopy(self.sources['Sheet2'][0]))
        plan, _ = p.build_plan('2026-12-07', self.cfg, self.sources, {'Sheet2:h0', '腾讯云:h0'})
        self.assertEqual(len({a['source_key'] for a in plan['articles']}), 16)
        self.assertFalse(any(a['source_key'].endswith(':h0') for a in plan['articles']))

    def test_same_title_with_different_source_hash_is_not_selected_twice(self):
        duplicate = copy.deepcopy(self.sources['Sheet2'][0])
        duplicate['source_key'] = 'Sheet2:different-hash'
        self.sources['Sheet2'].insert(1,duplicate)
        plan,_=p.build_plan('2026-12-07',self.cfg,self.sources,set())
        chosen={a['source_key'] for a in plan['articles']}
        self.assertNotIn('Sheet2:different-hash',chosen)

    def test_used_title_survives_brand_and_hash_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            p.write_json(root/'data/source_usage.json',{'records':[{
                'title':'把 AlphaFeed 封装成工具','source_key':'Sheet2:old','used':True}]})
            (root/'data/source_articles.xlsx').touch()
            sources={'Sheet2':[{'title':'把 QuantDash 封装成工具','source_key':'Sheet2:new'},
                               {'title':'完全不同的题目','source_key':'Sheet2:unused'}]}
            with patch.object(p,'load_sources',return_value=sources):
                used=p.collect_used(root,{'source_keys':[]})
            self.assertIn('Sheet2:old',used)
            self.assertIn('Sheet2:new',used)
            self.assertNotIn('Sheet2:unused',used)

    def test_original_workbook_used_titles_are_excluded_without_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'data').mkdir();(root/'data/source_articles.xlsx').touch()
            sources={'腾讯云':[{'title':'历史工具题','source_key':'腾讯云:old','original_used':True}],
                     'Sheet2':[{'title':'历史工具题','source_key':'Sheet2:new','original_used':False}]}
            with patch.object(p,'load_sources',return_value=sources):
                used=p.collect_used(root,{'source_keys':[]})
            self.assertIn('腾讯云:old',used)
            self.assertIn('Sheet2:new',used)

    def test_new_plan_titles_are_unique_across_both_source_sheets(self):
        self.sources['腾讯云'][0]['title']=self.sources['Sheet2'][0]['title']
        plan,inputs=p.build_plan('2026-12-08',self.cfg,self.sources,set())
        self.assertEqual(len({p.title_key(row['title']) for row in inputs.values()}),16)

    def test_exhaustion_never_reuses(self):
        self.sources['腾讯云'] = self.sources['腾讯云'][:7]
        with self.assertRaisesRegex(ValueError, 'only 7'):
            p.build_plan('2026-12-07', self.cfg, self.sources, set())

    def test_cross_sheet_overlap_does_not_starve_exact_shared_supply(self):
        self.sources['Sheet2'] = self.sources['Sheet2'][:8]
        for n in range(6):
            self.sources['腾讯云'][n]['title'] = self.sources['Sheet2'][n + 1]['title']
        plan, inputs = p.build_plan('2026-12-15', self.cfg, self.sources, set())
        self.assertEqual(len(plan['articles']), 22)
        self.assertEqual(len({p.title_key(x['title']) for x in inputs.values()}), 16)
        self.assertEqual([x['source_key'] for x in inputs.values() if x['sheet'] == 'Sheet2'],
                         [x['source_key'] for x in self.sources['Sheet2']])

    def test_shared_selection_preserves_scarce_tencent_titles(self):
        self.sources['腾讯云'] = self.sources['腾讯云'][:8]
        for n in range(8):
            self.sources['Sheet2'][n]['title'] = self.sources['腾讯云'][n]['title']
        _, inputs = p.build_plan('2026-12-15', self.cfg, self.sources, set())
        self.assertEqual([x['source_key'] for x in inputs.values() if x['sheet'] == 'Sheet2'],
                         [x['source_key'] for x in self.sources['Sheet2'][8:16]])
        self.assertEqual(len({p.title_key(x['title']) for x in inputs.values()}), 16)

    def test_true_cross_sheet_shortage_still_refuses_reuse(self):
        for sheet in self.sources:
            self.sources[sheet] = self.sources[sheet][:8]
        for n in range(8):
            self.sources['腾讯云'][n]['title'] = self.sources['Sheet2'][n]['title']
        original = copy.deepcopy(self.sources)
        with self.assertRaisesRegex(ValueError, 'cross-sheet title deduplication; no reuse'):
            p.build_plan('2026-12-15', self.cfg, self.sources, set())
        self.assertEqual(self.sources, original)

    def test_source_faq_explicit_questions_remain_compatible(self):
        self.assertEqual(p.source_faq_questions('常见问题（FAQ）\nQ：问题一？\nA：说明。\nQ：问题二？\nA：说明。'),
                         ['问题一？', '问题二？'])

    def test_source_faq_unlabelled_questions_are_required(self):
        body = '为什么需要数据？\n介绍。\n常见问题\n如何处理限频？\n降低频率。\n需要重试吗？\n按错误判断。\n示例来源\n其他问题？'
        self.assertEqual(p.source_faq_questions(body), ['如何处理限频？', '需要重试吗？'])

    def test_source_faq_markdown_heading_and_question_format(self):
        self.assertEqual(p.source_faq_questions('## FAQ\n**Can I retry?**\nYes.\n## 参考\nLink?'),
                         ['Can I retry?'])

    def test_source_without_faq_does_not_infer_rhetorical_questions(self):
        self.assertEqual(p.source_faq_questions('为什么要复权？\n说明。\n参考\n如何阅读？'), [])

    def test_restores_same_day_before_allocating(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            p.write_json(root / 'output/2026-12-07/plan.json', self.plan)
            self.assertEqual(p.prepare(root, '2026-12-07')['status'], 'restored_existing_plan')

    def test_reject_duplicate_article_id(self):
        value = self.articles()
        value['articles'][-1]['article_id'] = value['articles'][0]['article_id']
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            p.validate_articles(self.plan, value)

    def test_juejin_summary_requirement_checked_before_delivery(self):
        # Historical plans retain their original IDs and validation behavior.
        cfg = copy.deepcopy(self.cfg)
        cfg['disabled_platforms'] = []
        for group in ('A', 'B', 'D'):
            cfg['groups'][group].append('juejin')
        self.plan, _ = p.build_plan('2026-12-07', cfg, self.sources, set())
        value = self.articles()
        index = next(i for i, a in enumerate(self.plan['articles']) if a['platform'] == 'juejin')
        value['articles'][index]['summary'] = '摘' * 49
        with self.assertRaisesRegex(ValueError, 'Juejin summary must contain at least 50'):
            p.validate_articles(self.plan, value)
        value['articles'][index]['summary'] = '  ' + '摘' * 50 + '  '
        result = p.validate_articles(self.plan, value)
        self.assertEqual(len(result), 28)

    def test_reject_duplicate_bodies_and_short_articles(self):
        value = self.articles()
        value['articles'][-1].update({k: value['articles'][0][k] for k in ('title', 'body_markdown')})
        with self.assertRaisesRegex(ValueError, 'duplicate title'):
            p.validate_articles(self.plan, value)
        value = self.articles()
        value['articles'][0]['body_markdown'] = '不足'
        with self.assertRaisesRegex(ValueError, 'length'):
            p.validate_articles(self.plan, value)

    def test_plan_owns_account_not_generated_content(self):
        value = self.articles()
        value['articles'][0]['account_id'] = 'csdn_d'
        result = p.validate_articles(self.plan, value)
        self.assertEqual(result[0]['account_id'], 'csdn_a')

    def test_output_is_group_then_slot_order(self):
        articles = p.validate_articles(self.plan, self.articles())
        text = p.markdown('2026-12-07', articles)
        self.assertEqual(text.count('<!-- article:'), 22)
        self.assertLess(text.index('## A组'), text.index('## B组'))
        self.assertLess(text.index('2026-12-07_1500_A_csdn'), text.index('2026-12-07_1300_B_csdn'))

    def test_combined_headings_do_not_change_code(self):
        body = '## 方法\n```python\n# 保留代码注释\nprint(1)\n```\n### 说明'
        rendered = p.combined_body(body)
        self.assertTrue(rendered.startswith('##### 方法'))
        self.assertIn('\n# 保留代码注释\n', rendered)
        self.assertTrue(rendered.endswith('###### 说明'))

    def test_production_gate_precedes_network(self):
        with self.assertRaisesRegex(ValueError, 'prerequisites'):
            p.publish(ROOT, '2026-12-07', '13:00', True)

    def test_vpn_transport_retains_pinned_identity(self):
        with patch.dict(p.os.environ, {'PUBLISH_SSH_USE_VPN_PROXY': 'true',
                                      'PUBLISH_SSH_HOST_KEY_ALIAS': '111.229.157.34'}), \
                patch.object(p.shutil, 'which', return_value='/usr/bin/socat'):
            cmd = p.ssh_command('/secret/key', '/secret/hosts', '100.64.0.1', 'ubuntu', '22', 'true')
        self.assertIn('StrictHostKeyChecking=yes', cmd)
        self.assertIn('HostKeyAlias=111.229.157.34', cmd)
        proxy = next(x for x in cmd if x.startswith('ProxyCommand='))
        self.assertIn('proxyport=8088,resolve=0', proxy)
        self.assertIn('ubuntu@100.64.0.1', cmd)

    def test_vpn_proxy_missing_client_fails_before_ssh(self):
        with patch.dict(p.os.environ, {'PUBLISH_SSH_USE_VPN_PROXY': 'true'}), \
                patch.object(p.shutil, 'which', return_value=None):
            with self.assertRaisesRegex(ValueError, 'socat is required'):
                p.ssh_command('key', 'hosts', '100.64.0.1', 'ubuntu', '22', 'true')


if __name__ == '__main__':
    unittest.main()
