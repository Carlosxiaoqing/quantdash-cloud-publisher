import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lab_health as lab


class Health(unittest.TestCase):
    def setUp(self):
        self.body = '## 4. 参考\n- [SDK](https://docs.quantdash.net/)'
        self.url = lab.link('average','tencent')
        self.api = lab.link('api','tencent')
        self.report = {'checked_at':'2026-12-19T20:00:00+00:00', 'urls':{self.url:'ok'}}

    def test_add_once(self):
        body, _ = lab.footer('均线', self.body, 'tencent-cloud', self.report)
        self.assertIn(self.url, body)
        self.assertEqual(lab.footer('均线', body, 'tencent-cloud', self.report)[0], body)
        with self.assertRaises(ValueError):
            lab.footer('均线',body,'zhihu',self.report)

    def test_fallback_and_outage(self):
        self.report['urls'] = {self.url:'offline',self.api:'ok'}
        self.assertIn(self.api, lab.footer('均线',self.body,'tencent-cloud',self.report)[0])
        self.report['urls'][self.api]='offline'
        body, meta = lab.footer('均线',self.body,'tencent-cloud',self.report)
        self.assertEqual(body,self.body)
        self.assertEqual(meta['status'],'offline')

    def test_old_report(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'evidence/lab-health.json'
            path.parent.mkdir()
            path.write_text(json.dumps(self.report))
            now = dt.datetime.fromisoformat(self.report['checked_at'])
            self.assertEqual(lab.recent_report(Path(d),now),self.report)
            stale = lab.recent_report(Path(d),now+dt.timedelta(days=2))
            body,meta = lab.footer('均线',self.body,'tencent-cloud',stale)
            self.assertEqual(meta['status'],'unknown')
            self.assertIn(self.url,body)

    def test_http_failures(self):
        for codes, result in [([0],'unknown'),([403],'unknown'),([503,200],'unknown'),
                              ([404,404],'offline'),([503,503],'offline')]:
            with patch.object(lab,'fetch',side_effect=[(code,'') for code in codes]):
                self.assertEqual(lab.check(self.url)[0],result)
