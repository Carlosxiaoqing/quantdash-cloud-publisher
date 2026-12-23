import ast
import hashlib
import importlib.util
from pathlib import Path
import sys
import types
import unittest
import tempfile
from contextlib import contextmanager
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('new_editor_patch', ROOT/'scripts/patch_tencent_new_editor.py')
patcher = importlib.util.module_from_spec(spec);spec.loader.exec_module(patcher)
SOURCE = (ROOT/'scripts/server_adapters/tencent_cloud_new_editor.py').read_text()
FACTORY = (ROOT/'tests/fixtures/tencent_factory_reviewed.py').read_text()


def editor_namespace():
    tree=ast.parse(SOURCE)
    tree.body=[n for n in tree.body if not (isinstance(n,ast.ImportFrom) and n.level)]
    ns={'TencentCloudBrowserPublisher':type('Base',(),{}),
        '_TencentCloudDraftLoadIncomplete':RuntimeError,
        '_normalize_editor_text':lambda s:s.replace('\r\n','\n').strip(),
        '_editor_value':lambda x:x.input_value()}
    exec(compile(tree,'new-editor-under-test','exec'),ns)
    return ns


class NativeEditorTests(unittest.TestCase):
    def test_profile_restored_tab_is_not_used_for_a_new_task(self):
        ns = editor_namespace()
        fresh = types.SimpleNamespace(closed=False)
        fresh.close = lambda: setattr(fresh, 'closed', True)
        restored = types.SimpleNamespace(context=types.SimpleNamespace(new_page=lambda: fresh))
        @contextmanager
        def opened(self):
            yield restored
        ns['TencentCloudBrowserPublisher']._open_page = opened
        pub = ns['TencentCloudNewEditorPublisher']()
        with pub._open_page() as page:
            self.assertIs(page, fresh)
            self.assertIsNot(page, restored)
            self.assertFalse(fresh.closed)
        self.assertTrue(fresh.closed)

    def test_initialization_failure_saves_counts_without_url_secrets_or_text(self):
        ns = editor_namespace()
        pub = ns['TencentCloudNewEditorPublisher']()
        with tempfile.TemporaryDirectory() as folder:
            pub.artifacts_dir = Path(folder)
            page = types.SimpleNamespace(
                url='https://cloud.tencent.com/developer/article/write-new?draftId=123&token=PRIVATE_VALUE',
                evaluate=lambda _: {'native_titles': 0, 'markdown_models': 0})
            with self.assertRaisesRegex(RuntimeError, 'blank'):
                pub._prepare_markdown_editor(page)
            records = list(Path(folder).glob('tencent-native-init-*.json'))
            self.assertEqual(len(records), 1)
            text = records[0].read_text()
            self.assertIn('markdown_models', text)
            self.assertNotIn('PRIVATE_VALUE', text)
            self.assertNotIn('123', text)

    def test_text_fences_are_preserved_and_accepted(self):
        ns=editor_namespace();body='说明\n```text\n0 10 * * 6 example\n```\n```python\nx = 2 * 3\n```'
        original=body;ns['validate_code_fences'](body);self.assertEqual(body,original)
    def test_unlabeled_and_unclosed_fences_fail(self):
        check=editor_namespace()['validate_code_fences']
        for body in ['```\ntext\n```','```python\nx = 1','~~~\nx\n~~~']:
            with self.subTest(body=body),self.assertRaises(ValueError):check(body)
    def test_inner_short_fence_does_not_close_long_fence(self):
        check=editor_namespace()['validate_code_fences']
        check('````markdown\n```python\nx=1\n```\n````')
        with self.assertRaises(ValueError):check('````markdown\n```\n')
    def test_ambiguous_or_occupied_blank_editor_is_not_overwritten(self):
        ns=editor_namespace();pub=ns['TencentCloudNewEditorPublisher']()
        class Title:
            def count(self):return 2
        class Page:
            url='https://cloud.tencent.com/developer/article/write-new'
            def wait_for_function(self,*a,**kw):pass
            def locator(self,*a):return Title()
        with self.assertRaisesRegex(RuntimeError,'ambiguous'):pub._prepare_markdown_editor(Page())
    def test_existing_draft_url_cannot_be_treated_as_blank_compose(self):
        ns=editor_namespace();pub=ns['TencentCloudNewEditorPublisher']()
        with self.assertRaisesRegex(RuntimeError,'blank'):
            pub._prepare_markdown_editor(types.SimpleNamespace(url='https://cloud.tencent.com/developer/article/write-new?draftId=123'))
    def test_full_model_readback_rejects_changed_code(self):
        ns=editor_namespace();pub=ns['TencentCloudNewEditorPublisher']()
        clock=types.SimpleNamespace(now=0)
        ns['time']=types.SimpleNamespace(monotonic=lambda:clock.now)
        class Page:
            def wait_for_timeout(self,ms):clock.now+=ms/1000
        title=types.SimpleNamespace(input_value=lambda:'Approved title')
        pub._maybe_first_visible=lambda *args:title
        pub._new_body=lambda page:'```python\nx = 23\n```'
        article=types.SimpleNamespace(title='Approved title',body_markdown='```python\nx = 2 * 3\n```')
        with self.assertRaisesRegex(RuntimeError,'did not match'):pub._verify_existing_editor_content(Page(),article)
    def legacy_page(self, title='', body='', body_ready=True):
        ns=editor_namespace();pub=ns['TencentCloudNewEditorPublisher']()
        clock=types.SimpleNamespace(now=0)
        ns['time']=types.SimpleNamespace(monotonic=lambda:clock.now)
        ns['_editor_body_value']=lambda page:page.old_body
        class Control:
            def __init__(self,page,kind):self.page=page;self.kind=kind
            def count(self):
                if self.kind=='new':return int(self.page.switched)
                if self.kind=='rich':return int(not self.page.switched and body_ready)
                return int(not self.page.switched)
            def input_value(self):return '' if self.kind=='new' else title
            def is_visible(self):return True
            def click(self,**kw):self.page.clicks+=1;self.page.switched=True;self.page.url='https://cloud.tencent.com/developer/article/write-new'
        class Page:
            url='https://cloud.tencent.com/developer/article/write'
            switched=False;clicks=0;old_body=body
            def locator(self,selector):return Control(self,'new' if 'cdc-article' in selector else 'rich' if 'DraftEditor' in selector else 'old')
            def get_by_role(self,*a,**kw):return Control(self,'save')
            def get_by_text(self,*a,**kw):return Control(self,'switch')
            def evaluate(self,code):return self.switched
            def wait_for_timeout(self,ms):clock.now+=ms/1000
        pub._new_body=lambda page:''
        return pub,Page()
    def test_blank_legacy_preference_migrates_once_to_native(self):
        pub,page=self.legacy_page();pub._prepare_markdown_editor(page)
        self.assertEqual(page.clicks,1);self.assertTrue(page.url.endswith('write-new'))
    def test_nonblank_legacy_title_is_never_migrated(self):
        pub,page=self.legacy_page(title='User draft')
        with self.assertRaisesRegex(RuntimeError,'nonblank'):pub._prepare_markdown_editor(page)
        self.assertEqual(page.clicks,0)
    def test_nonblank_legacy_body_is_never_migrated(self):
        pub,page=self.legacy_page(body='User text')
        with self.assertRaisesRegex(RuntimeError,'nonblank'):pub._prepare_markdown_editor(page)
        self.assertEqual(page.clicks,0)
    def test_missing_legacy_body_is_not_proof_of_blankness(self):
        pub,page=self.legacy_page(body_ready=False)
        with self.assertRaisesRegex(RuntimeError,'uniquely ready'):pub._prepare_markdown_editor(page)
        self.assertEqual(page.clicks,0)
    def test_final_click_and_receipt_logic_are_inherited(self):
        tree=ast.parse(SOURCE);methods={n.name for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)}
        for name in ['publish_draft','_run_existing_draft_publish','_wait_for_publication','check_publication','create_draft']:
            self.assertNotIn(name,methods)


class MigrationTests(unittest.TestCase):
    def patched_factory(self):
        with patch.object(patcher,'REVIEWED_LEGACY_SHA256',hashlib.sha256(FACTORY.encode()).hexdigest()):
            return patcher.patch_source(FACTORY)
    def test_factory_is_only_changed_function_and_unknown_source_stops(self):
        changed=self.patched_factory();self.assertIn(patcher.MARKER,changed)
        with self.assertRaises(ValueError):patcher.patch_source(FACTORY+'\n# unknown\n')
        with self.assertRaises(ValueError):patcher.patch_source(FACTORY+'\n'+patcher.MARKER)
        with patch.object(patcher,'PATCHED_LEGACY_SHA256',hashlib.sha256(changed.encode()).hexdigest()):
            self.assertEqual(patcher.patch_source(changed),changed)
    def test_saved_legacy_jobs_stay_legacy_and_new_jobs_route_native(self):
        changed=self.patched_factory()
        class Legacy:
            def __init__(self,**kwargs):self.kwargs=kwargs
        class Native(Legacy):pass
        module=types.ModuleType('test_publishers.tencent_cloud_new_editor');module.TencentCloudNewEditorPublisher=Native
        pkg=types.ModuleType('test_publishers');pkg.__path__=[]
        config=types.SimpleNamespace(editor_url='https://cloud.tencent.com/developer/article/write')
        ns={'__package__':'test_publishers','TencentCloudBrowserPublisher':Legacy,
            'TencentCloudBrowserConfig':types.SimpleNamespace(load=lambda path:config),
            'platform_directory':lambda *args:Path('/tmp/platform')}
        with patch.dict(sys.modules,{'test_publishers':pkg,'test_publishers.tencent_cloud_new_editor':module}):
            exec(changed,ns)
            self.assertIs(type(ns['publisher_from_environment'](Path('/tmp/job'))),Legacy)
            config.editor_url='https://cloud.tencent.com/developer/article/write-new'
            self.assertIs(type(ns['publisher_from_environment'](Path('/tmp/job'))),Native)
    def test_config_copy_keeps_metadata_and_legacy_input_unchanged(self):
        old={'editor_url':'https://cloud.tencent.com/developer/article/write','selectors':{'body':[{'kind':'css','value':'legacy'}]},'publish_api_paths':['known'],'draft_url_template':'known','untouched':'keep'}
        new=patcher.new_editor_config(old)
        self.assertTrue(old['editor_url'].endswith('/write'))
        self.assertEqual(old['selectors']['body'][0]['value'],'legacy')
        self.assertEqual(new['publish_api_paths'],old['publish_api_paths']);self.assertEqual(new['untouched'],'keep')
        self.assertEqual(new['selectors']['publish'][0]['value'],'去发布')
        self.assertEqual(new['selectors']['save_draft'][0]['value'],'存草稿')
        self.assertNotIn('legacy',new['selectors']['body'][0]['value'])

if __name__=='__main__':unittest.main()
