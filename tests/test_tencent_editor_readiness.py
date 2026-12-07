import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('editor_patch',ROOT/'scripts/patch_tencent_editor_readiness.py')
patcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(patcher)
SOURCE=(ROOT/'tests/fixtures/tencent_editor_reviewed.py').read_text()


class Control:
    def __init__(self,page,kind):self.page,self.kind=page,kind
    def count(self):
        if self.kind=='new_title':return int(not self.page.legacy)
        if self.kind=='new_body':return int(self.page.ready and not self.page.legacy)
        return 1
    def input_value(self,**kw):return ''
    def inner_text(self,**kw):return self.page.content
    def filter(self,**kw):return self
    def locator(self,value):return Control(self.page,'radio')
    def wait_for(self,**kw):pass
    def is_checked(self,**kw):return True
    def get_by_role(self,*args,**kw):return Control(self.page,'confirm')
    def click(self,**kw):
        self.page.clicks+=1
        if self.kind=='confirm':self.page.legacy=True


class Page:
    def __init__(self,content='\n'):
        self.ready=False;self.legacy=False;self.waits=0;self.clicks=0
        self.content=content;self.url='https://cloud.tencent.com/developer/article/write-new'
    def locator(self,value):
        kind='new_title' if value.startswith('textarea.') else 'new_body' if value.startswith('.cm-content') else 'other'
        return Control(self,kind)
    def get_by_text(self,*args,**kw):return Control(self,'text')
    def wait_for_timeout(self,ms):self.waits+=1;self.ready=True


class EditorReadinessTests(unittest.TestCase):
    def publisher(self):
        ns={};exec(patcher.patch_source(SOURCE),ns)
        publisher=ns['Publisher']()
        publisher._maybe_first_visible=lambda page,key: object() if page.legacy else None
        return publisher

    def test_title_ready_before_body_waits_then_switches(self):
        page=Page();self.publisher()._ensure_legacy_editor(page)
        self.assertGreaterEqual(page.waits,1)
        self.assertTrue(page.legacy)

    def test_nonblank_content_is_still_rejected(self):
        page=Page('Existing article')
        with self.assertRaisesRegex(RuntimeError,'non-blank'):
            self.publisher()._ensure_legacy_editor(page)
        self.assertEqual(page.clicks,0)

    def test_unverified_url_is_still_rejected(self):
        page=Page();page.url='https://other.example/write-new'
        with self.assertRaisesRegex(RuntimeError,'unverified'):
            self.publisher()._ensure_legacy_editor(page)
        self.assertEqual(page.clicks,0)

    def test_patch_is_idempotent(self):
        patched=patcher.patch_source(SOURCE)
        self.assertEqual(patcher.patch_source(patched),patched)
