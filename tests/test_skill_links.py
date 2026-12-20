import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import skill_links as s


class Skills(unittest.TestCase):
    def test_scope(self):
        for key, title, body in [
            ('stock-quotes', 'Python盘中行情监控', '自选股最新价与盘口'),
            ('market-report', 'A股自选股日报', '按自选股生成收盘报告'),
            ('screen-premarket-stocks', 'A股盘前选股', '开盘前筛选候选股'),
            ('akshare-migration', 'AKShare 接口迁移', '替换 akshare 代码'),
            ('download-market-data', '日线批量下载', '多只股票历史行情导出')]:
            self.assertEqual(s.match(title, body), key)
        for title, body in [
            ('不能回退到实时行情', '股票最新价'),
            ('AKShare 和其他数据源比较', 'AKShare 迁移'),
            ('股票快照', '代码说明\n## 3. FAQ\n最新价'),
            ('A股盘前选股和自选股日报', '盘前筛选和自选股日报'),
            ('美股盘前选股', '美股盘前筛选与A股对照'),
            ('股价换算', '股票行情快照 最新价'),
            ('批量下载历史数据', '气温历史数据下载')]:
            self.assertIsNone(s.match(title, body))

    def test_identity_and_version(self):
        slug = 'quantdash-stock-quotes'
        ns = {'handle': s.OWNER, 'publicSlug': slug}
        row = {'slug': slug, 'namespace': ns, 'source': 'community', 'version': s.VERSION}
        detail = {'skill': dict(row, tags={'latest': s.VERSION}), 'namespace': ns,
                  'latestVersion': {'version': s.VERSION}}
        for item, expected in [(detail, True), (None, False), (dict(detail, latestVersion={'version': ''}), False),
                               (dict(detail, namespace={'handle': 'other'}), False),
                               (dict(detail, reviewStatus='pending'), False)]:
            with patch.object(s, 'fetch', side_effect=[{'data': {'skills': [row]}}, item]):
                self.assertEqual(s.probe()['stock-quotes'] == 'public', expected)
        with patch.object(s, 'fetch', return_value=None):
            self.assertNotIn('public', s.probe().values())

    def test_position_and_gate(self):
        state = {'version': s.VERSION, 'listings': {}, 'tencent': {'enabled': False}}
        body = '股票最新价\n- 参考\n- https://quantdash-marketlab.pages.dev/'
        def add(platform):
            return s.footer('股票快照', body, platform, state)[0]
        self.assertEqual(add('csdn'), body)
        state['listings']['stock-quotes'] = 'public'
        self.assertEqual(add('tencent-cloud'), body)
        for platform in ('csdn', 'zhihu'):
            updated = add(platform)
            self.assertEqual(updated.splitlines()[-2], s.LINES['stock-quotes'])
            self.assertEqual(s.strip(updated), body)
        with self.assertRaises(ValueError):
            s.strip('https://skillhub.cn/skills/other')

    def test_feedback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day = root/'output/2026-12-20'
            (root/'config').mkdir()
            articles = []
            for folder in ['receipts', 'final-receipts']:
                (day/folder).mkdir(parents=True)
            for i in range(8):
                aid = f'2026-12-20_1300_{i}_tencent-cloud'
                row = dict(article_id=aid, platform='tencent-cloud', content_sha256='abc')
                articles.append(dict(row, body_markdown=s.LINES['market-report'] if i != 6 else 'other'))
                receipt = dict(row, status='published')
                if i in [0, 4, 6]:
                    receipt['live_query'] = {'query_result': {'detail': '审核未通过'}}
                if i == 7:
                    receipt.update(status='failed', detail='网络超时')
                for folder in ['receipts', 'final-receipts']:
                    (day/folder/(aid+'.json')).write_text(json.dumps(receipt))
            (day/'validated.json').write_text(json.dumps({'articles': articles}))
            def gate():
                return s.tencent_gate(root, '2026-12-21')
            self.assertTrue(gate()['enabled'])
            self.assertEqual(len(gate()['history']), 5)
            config = root/'config/skill-links.json'
            for result in ['rejected', 'approved']:
                config.write_text(json.dumps({'tencent_enabled': True, 'feedback': {articles[5]['article_id']: result}}))
                self.assertEqual(gate()['enabled'], result == 'approved')
            config.write_text('{"tencent_enabled": false}')
            self.assertFalse(gate()['enabled'])

    def test_additional_tasks(self):
        for key, title, body in [
            ('stock-analysis', '个股趋势分析', '单只股票的均线变化'),
            ('stock-comparison', '两只股票收益对比', '多只股票按共同交易日比较'),
            ('market-overview', 'A股涨跌家数', '全市场涨跌分布'),
            ('etf-research', 'ETF 回撤对比', '比较两只 ETF 波动率'),
            ('minute-research', 'A股早盘分钟线', '分钟行情的成交量'),
            ('data-quality', '日K清洗', '日线的重复时间与异常价格'),
            ('build-stock-database', '行情 SQLite 建库', '股票日线表结构')]:
            self.assertEqual(s.match(title, body), key)
            self.assertIsNone(s.match(title, '无关正文\n## 参考\n' + body))
        self.assertIsNone(s.match('美股盘中分钟线', '美股分钟线成交量'))
        self.assertEqual(len(s.RULES), 12)

    def test_channel_selection(self):
        key = 'data-quality'
        body = '行情表质检\n- https://quantdash-marketlab.pages.dev/'
        state = dict(version=s.VERSION, listings={key:'public'}, clawhub={key:'0.3.1'}, tencent={'enabled':True})
        for title, links in [('ClawHub 行情质检', s.CLAW), ('行情质检', s.LINES)]:
            updated, selected = s.footer(title, body, 'csdn', state)
            self.assertEqual(selected,key)
            self.assertEqual(updated.splitlines()[-2],links[key])
            self.assertEqual(s.strip(updated),body)
        state['listings'] = {}
        self.assertEqual(s.footer('SkillHub 行情质检', body,'csdn',state),(body,None))
        self.assertIn(s.CLAW[key],s.footer('行情质检',body,'csdn',state)[0])
        state['tencent']['enabled'] = False
        self.assertEqual(s.footer('行情质检',body,'tencent-cloud',state),(body,None))
        state['clawhub'] = {}
        self.assertEqual(s.footer('行情质检',body,'csdn',state),(body,None))
