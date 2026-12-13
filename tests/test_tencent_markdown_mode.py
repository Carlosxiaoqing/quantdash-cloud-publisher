import ast
import importlib.util
from pathlib import Path
import tempfile
import types
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('mode_patch',ROOT/'scripts/patch_tencent_markdown_mode.py')
patcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(patcher)
SOURCE=(ROOT/'tests/fixtures/tencent_markdown_mode_reviewed.py').read_text()
class Locator:
    def __init__(self,page,kind):self.page=page;self.kind=kind
    def count(self):
        if self.kind=='switch':return self.page.switch_count if self.page.now>=self.page.switch_at else 0
        threshold = self.page.title_at if self.kind=='title' else self.page.rich_at
        return 1 if self.page.now>=threshold else 0
    @property
    def first(self):return self
    def is_visible(self):return self.page.now>=self.page.visible_at
    def click(self,**kwargs):self.page.clicks+=1;self.page.clicked_at=self.page.now
    def input_value(self,**kwargs):return self.page.title
    def inner_text(self,**kwargs):return self.page.body
class Page:
    url='https://cloud.tencent.com/developer/article/write'
    def __init__(self, switch_at=600, visible_at=1000, ready_delay=400, ready=False):
        self.now=0;self.switch_at=switch_at;self.visible_at=visible_at;self.ready_delay=ready_delay
        self.ready=ready;self.clicks=0;self.clicked_at=None;self.switch_count=1
        self.title='';self.body='';self.occupied=False;self.generic_waits=0;self.title_at=0;self.rich_at=0
    def get_by_text(self,*args,**kwargs):return Locator(self,'switch')
    def locator(self,selector):return Locator(self,'title' if 'article-title' in selector else 'rich')
    def wait_for_timeout(self,ms):self.now+=ms
    def evaluate(self,expression):
        if 'Boolean((' in expression:
            return self.ready or (self.clicked_at is not None and self.ready_delay is not None and self.now>=self.clicked_at+self.ready_delay)
        if 'const count = s' in expression:return {'monaco_model_count':2,'rich_text_count':1,'cookie':'do not persist','body':'private'}
        return self.occupied
class MarkdownModeTests(unittest.TestCase):
    def publisher(self,page,folder):
        ns={};exec(patcher.patch_source(SOURCE),ns)
        ns['time']=types.SimpleNamespace(monotonic=lambda:page.now/1000)
        obj=ns['Publisher']();obj.artifacts_dir=Path(folder)
        obj._ensure_legacy_editor=lambda page:None
        def generic(*args,**kwargs):page.generic_waits+=1;return object()
        obj._wait_visible=generic
        return obj
    def test_late_switch_and_model_wait_instead_of_accepting_rich_text(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page();self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,1);self.assertGreaterEqual(p.now,1400);self.assertEqual(p.generic_waits,0)
    def test_already_ready_markdown_never_switches_even_if_content_present(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(ready=True);p.title='existing draft';self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,0)
    def test_nonblank_editor_refuses_mode_change(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(switch_at=0,visible_at=0);p.body='existing content'
            with self.assertRaisesRegex(RuntimeError,'nonblank'):self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,0)
    def test_ambiguous_models_never_select_or_toggle(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(switch_at=0,visible_at=0);p.occupied=True
            with self.assertRaisesRegex(RuntimeError,'ambiguous'):self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,0)
    def test_timeout_never_repeats_switch_and_logs_no_content(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(switch_at=0,visible_at=0,ready_delay=None)
            with self.assertRaisesRegex(RuntimeError,'uniquely writable'):self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,1);self.assertEqual(p.now,45000)
            data=next(Path(folder).glob('*.json')).read_text();self.assertNotIn('private',data);self.assertNotIn('cookie',data)
    def test_multiple_switches_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(switch_at=0,visible_at=0);p.switch_count=2
            with self.assertRaisesRegex(RuntimeError,'ambiguous'):self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,0)
    def test_cold_rich_editor_mounts_after_visible_switch(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(switch_at=0,visible_at=0);p.rich_at=2600
            self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,1);self.assertGreaterEqual(p.clicked_at,2600)
    def test_late_title_and_body_are_both_required_before_switch(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(switch_at=0,visible_at=0);p.title_at=1400;p.rich_at=2200
            self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertGreaterEqual(p.clicked_at,2200);self.assertEqual(p.clicks,1)
    def test_never_mounted_blank_controls_time_out_without_switching(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(switch_at=0,visible_at=0);p.rich_at=100000
            with self.assertRaisesRegex(RuntimeError,'uniquely writable'):
                self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,0);self.assertEqual(p.now,45000)
    def test_nonblank_content_after_late_mount_is_still_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Page(switch_at=0,visible_at=0);p.rich_at=1200;p.body='existing draft body'
            with self.assertRaisesRegex(RuntimeError,'nonblank'):
                self.publisher(p,folder)._prepare_markdown_editor(p)
            self.assertEqual(p.clicks,0)
    def test_reviewed_deployed_v1_can_migrate_and_remains_idempotent(self):
        previous=(ROOT/'tests/fixtures/tencent_markdown_mode_v1_reviewed.py').read_text()
        changed=patcher.patch_source(previous)
        self.assertIn('markdown-mode-ready-v2',changed)
        self.assertEqual(patcher.patch_source(changed),changed)
        with self.assertRaises(ValueError):
            patcher.patch_source(previous.replace('deadline = time.monotonic() + 45','deadline = time.monotonic() + 46'))
    def test_idempotence_reviewed_anchor_and_body_write_guards(self):
        changed=patcher.patch_source(SOURCE);self.assertEqual(patcher.patch_source(changed),changed)
        def setter(s):return ast.get_source_segment(s,next(x for x in ast.walk(ast.parse(s)) if isinstance(x,ast.FunctionDef) and x.name=='_set_editor_body'))
        self.assertEqual(setter(SOURCE),setter(changed))
        with self.assertRaises(ValueError):patcher.patch_source(SOURCE.replace('timeout=15000','timeout=16000'))
if __name__=='__main__':unittest.main()
