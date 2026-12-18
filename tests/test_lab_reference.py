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
