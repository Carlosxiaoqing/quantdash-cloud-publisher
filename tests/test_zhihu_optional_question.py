"""Offline regression tests against the actual reviewed adapter methods.

The adapter file is supplied explicitly. These tests extract only the methods
under test, so they never import Playwright or connect to a platform.
"""
import ast
from contextlib import contextmanager
from dataclasses import dataclass
import importlib.util
import os
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "question_patch", ROOT / "scripts/patch_zhihu_optional_question.py"
)
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)


def adapter_class():
    path = os.environ.get('ZHIHU_ADAPTER_TEST_SOURCE') or str(ROOT / 'tests/fixtures/zhihu_adapter_reviewed.py')
    source = Path(path).read_text()
    if 'def _dismiss_question_search(' not in source:
        source = patcher.patched_source(source)
    tree = ast.parse(source)
    publisher = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ZhihuBrowserPublisher')
    methods = {'_select_question', '_dismiss_question_search', '_fill_publish_settings', '_assert_publish_settings', '_run_existing_draft_publish'}
    publisher.body = [n for n in publisher.body if isinstance(n, ast.FunctionDef) and n.name in methods]
    helpers = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in {'_normalized_text', '_expected_topics_covered'}]
    @dataclass
    class Result:
        remote_id: str
        public_url: str
        status: str
        missing_topics: tuple = ()
    clock = SimpleNamespace(monotonic=MagicMock(side_effect=iter(range(1000))))
    ns = {'re': re, 'time': clock, 'PublishResult': Result,
          '_validate_zhihu_edit_url': lambda url: None,
          '_draft_id_from_url': lambda url: '123',
          'require_calibrated_selectors': lambda config, keys: None,
          '_safe_page_url': lambda url: url, '_timestamp': lambda: 'test'}
    body = [ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *helpers, publisher]
    exec(compile(ast.fix_missing_locations(ast.Module(body=body, type_ignores=[])), str(path), 'exec'), ns)
    return ns['ZhihuBrowserPublisher']


Adapter = adapter_class()


class OptionalQuestionTests(unittest.TestCase):
    def setUp(self):
        self.publisher = Adapter.__new__(Adapter)
        self.page = MagicMock()
        self.publisher._wait_visible = MagicMock()
        self.publisher._visible_locators = MagicMock(return_value=[])

    def test_no_query_does_not_open_dialog(self):
        self.assertEqual(self.publisher._select_question(self.page, '  '), '')
        self.publisher._wait_visible.assert_not_called()
        self.page.keyboard.press.assert_not_called()

    def test_patch_stops_when_reviewed_anchor_has_changed(self):
        source = (ROOT / 'tests/fixtures/zhihu_adapter_reviewed.py').read_text()
        changed = source.replace('Zhihu question query is required', 'upstream changed')
        with self.assertRaisesRegex(ValueError, 'reviewed version'):
            patcher.patched_source(changed)

    def test_no_result_closes_dialog_before_returning_skip(self):
        self.assertEqual(self.publisher._select_question(self.page, 'K线'), '')
        self.page.keyboard.press.assert_called_once_with('Escape')
        self.page.locator.assert_called_with('.QuestionSearchModal')
        self.page.locator.return_value.get_by_role.assert_called_once_with('button', name='搜索', exact=True)
        self.page.locator.return_value.wait_for.assert_called_once_with(state='hidden', timeout=5000)

    def test_modal_dismissal_error_is_not_suppressed(self):
        self.page.locator.return_value.wait_for.side_effect = RuntimeError('modal remains open')
        with self.assertRaisesRegex(RuntimeError, 'modal remains open'):
            self.publisher._select_question(self.page, 'K线')

    def test_search_ui_error_is_not_suppressed(self):
        self.publisher._wait_visible.side_effect = RuntimeError('login or search UI unavailable')
        with self.assertRaisesRegex(RuntimeError, 'UI unavailable'):
            self.publisher._select_question(self.page, 'K线')

    def test_existing_match_is_selected_as_before(self):
        first = MagicMock()
        first.evaluate.return_value = 'K线问题'
        self.publisher._visible_locators.return_value = [first]
        self.page.locator.return_value.inner_text.return_value = '已选择 1 个'
        self.publisher._maybe_first_visible = MagicMock()
        self.publisher._maybe_first_visible.return_value.inner_text.return_value = '已选 1 个问题'
        self.assertEqual(self.publisher._select_question(self.page, 'K线'), 'K线问题')
        first.click.assert_called_once()
        self.page.keyboard.press.assert_not_called()

    def test_unrelated_recommendation_is_skipped_without_selecting(self):
        recommended = MagicMock()
        recommended.evaluate.return_value = '与搜索关键词无关的推荐问题'
        self.publisher._visible_locators.return_value = [recommended]
        self.assertEqual(self.publisher._select_question(self.page, 'K线'), '')
        recommended.click.assert_not_called()
        self.page.keyboard.press.assert_called_once_with('Escape')

    def settings_fixture(self, question='未选择', declaration='包含 AI 辅助创作 作者对内容负责', topics=None):
        article = SimpleNamespace(add_cover=False, question_query='K线', creation_declaration='包含 AI 辅助创作 作者对内容负责', topics=['量化交易'])
        controls = {'question_selector': SimpleNamespace(inner_text=lambda: question),
                    'declaration_selector': SimpleNamespace(inner_text=lambda: declaration)}
        self.publisher._wait_visible = MagicMock(side_effect=lambda page, name: controls[name])
        self.publisher._maybe_first_visible = MagicMock(return_value=object())
        self.publisher._visible_texts = MagicMock(return_value=['量化交易'] if topics is None else topics)
        expected = {'selected_question': '', 'question_selection_skipped': True, 'question_skip_reason': 'no_selectable_result', 'topics': ['量化交易']}
        return article, expected

    def test_unselected_question_is_valid_only_with_explicit_skip(self):
        article, expected = self.settings_fixture()
        checked = self.publisher._assert_publish_settings(self.page, article, expected)
        self.assertTrue(checked['verified'])
        self.assertTrue(checked['question_selection_skipped'])
        del expected['question_selection_skipped']
        with self.assertRaisesRegex(RuntimeError, 'question read-back'):
            self.publisher._assert_publish_settings(self.page, article, expected)

    def test_skip_cannot_hide_existing_question_selection(self):
        article, expected = self.settings_fixture(question='已选 1 个问题')
        with self.assertRaisesRegex(RuntimeError, 'skipped question state'):
            self.publisher._assert_publish_settings(self.page, article, expected)

    def test_declaration_remains_required_when_question_skipped(self):
        article, expected = self.settings_fixture(declaration='无声明')
        with self.assertRaisesRegex(RuntimeError, 'creation declaration'):
            self.publisher._assert_publish_settings(self.page, article, expected)

    def test_topics_remain_required_when_question_skipped(self):
        article, expected = self.settings_fixture(topics=[])
        with self.assertRaisesRegex(RuntimeError, 'topic read-back'):
            self.publisher._assert_publish_settings(self.page, article, expected)

    def test_fill_settings_records_skip_reason(self):
        article = SimpleNamespace(add_cover=False, question_query='K线', creation_declaration='AI声明', topics=[])
        self.publisher._select_question = MagicMock(return_value='')
        self.publisher._select_declaration = MagicMock(return_value='AI声明')
        self.publisher._select_topics = MagicMock(return_value=[])
        self.publisher._visible_texts = MagicMock(return_value=[])
        result = self.publisher._fill_publish_settings(self.page, article)
        self.assertTrue(result['question_selection_skipped'])
        self.assertEqual(result['question_skip_reason'], 'no_selectable_result')

    def test_commit_continues_after_skip_and_clicks_final_once(self):
        article, expected = self.settings_fixture()
        article.job_id = 'test-job'
        self.publisher.config = object()
        self.publisher.artifacts_dir = MagicMock()
        self.publisher._load_existing_draft = MagicMock()
        self.publisher._open_publish_settings = MagicMock()
        self.publisher._fill_publish_settings = MagicMock(return_value=expected)
        final = MagicMock()
        final.is_disabled.return_value = False
        self.publisher._final_publish_button = MagicMock(return_value=final)
        self.publisher._wait_for_publication = MagicMock(return_value=SimpleNamespace(remote_id='123', public_url='', status='reviewing'))
        @contextmanager
        def opened():
            yield self.page
        self.publisher._open_page = opened
        before_click = MagicMock()
        result = self.publisher._run_existing_draft_publish(article, 'https://zhuanlan.zhihu.com/p/123/edit', commit=True, before_click=before_click)
        self.assertEqual(result.status, 'reviewing')
        self.assertEqual(final.click.call_args_list, [unittest.mock.call(trial=True), unittest.mock.call()])
        before_click.assert_called_once()
        checked = self.publisher._wait_for_publication.call_args.kwargs['settings']
        self.assertTrue(checked['question_selection_skipped'])


if __name__ == '__main__':
    unittest.main()
