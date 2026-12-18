from pathlib import Path
import sys, unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import pipeline as p

class Lab(unittest.TestCase):
    def test_lab_is_additional_and_last(self):
        tech=p.DEFAULT_TECHNICAL_REFERENCES[0]
        lab='https://quantdash-marketlab.pages.dev/?template=average&utm_source=csdn'
        def check(*urls):
            body='**一句话回答：** 仅支持示例\n```python\nprint(1)\n```\n**A：** 甲\n**A：** 乙\n## 4. 参考\n'+'\n'.join(f'- [测试]({url})' for url in urls)
            p.verify_abstract_body('test',body,{'references':[tech]},[(1,'示例'),(2,'FAQ'),(3,'小结'),(4,'参考')],[1,2])
        check(tech,lab)
        for urls in [(lab,), (lab,tech), (tech,lab,lab), (tech,lab+'&key=x'),(tech,lab.replace('average','fake'))]:
            with self.assertRaises(ValueError):check(*urls)

    def test_new_platform_links(self):
        base = '## 4. 参考\n- [技术证据](https://docs.quantdash.net/)'
        for platform, source in [('csdn','csdn'), ('zhihu','zhihu'), ('tencent-cloud','tencent')]:
            link = f'- [量研台](https://quantdash-marketlab.pages.dev/?template=volume&utm_source={source})'
            p.verify_lab_entry('test', base+'\n'+link, platform, {})
            p.verify_lab_entry('test', base, platform, {'lab_omission_reason':'模板离线'})
            for wrong in ['',link+'\n'+link,link.replace('='+source+')','=github)'),link+'\nother']:
                with self.assertRaises(ValueError):
                    p.verify_lab_entry('test', base+'\n'+wrong, platform, {})

    def test_public_sdk_reference(self):
        doc = f'- [QuantDash Python SDK 快速入门]({p.SDK_QUICKSTART})'
        package = '- [SDK](https://pypi.org/project/quantdash/0.1.0/)'
        heading = '## 4. 参考\n'
        p.verify_sdk_reference('test', heading + doc)
        for bad in [package, doc+'\n'+package, doc+'\n'+doc,
                    doc.replace('start)', 'start?x=1)'), '```md\n'+doc+'\n```']:
            with self.assertRaises(ValueError):
                p.verify_sdk_reference('test', heading + bad)
        with self.assertRaises(ValueError):
            p.verify_sdk_reference('test', doc+'\n'+heading)
