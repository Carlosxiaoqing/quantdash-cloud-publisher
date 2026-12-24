import ast
import importlib.util
import json
from pathlib import Path
import tempfile
import textwrap
import types
import unittest
from urllib.parse import parse_qs, urlparse

spec = importlib.util.spec_from_file_location('csdn_picker_patch', Path(__file__).parents[1] / 'scripts/server_adapters/patch_csdn_column_picker.py')
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)


class PickerTests(unittest.TestCase):
    def run_picker(self, ready_at=None, already_open=False, click_error=False):
        clock = types.SimpleNamespace(now=0.0)
        clock.monotonic = lambda: clock.now
        page = types.SimpleNamespace(url='https://editor.csdn.net/md/?articleId=7&token=SECRET')
        page.wait_for_timeout = lambda ms: setattr(clock, 'now', clock.now + ms / 1000)
        button = types.SimpleNamespace(clicks=0)
        def click():
            button.clicks += 1
            if click_error:
                raise ValueError('private form content')
        button.click = click
        options = object()
        def visible(page, field):
            if field == 'column_options':
                return options if already_open or (ready_at is not None and clock.now >= ready_at) else None
            return button if field == 'column_add' else None
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        pub = types.SimpleNamespace(_maybe_first_visible=visible, _first_visible=lambda page, field: button, artifacts_dir=Path(self.scratch.name))
        env = {'Any': object, 'time': clock, 'urlparse': urlparse, 'parse_qs': parse_qs, 'json': json, '_timestamp': lambda: 'test'}
        exec(textwrap.dedent(patch.METHOD_SOURCE), env)
        return lambda: env['_open_column_picker'](pub, page), button, options, clock, pub

    def test_existing_picker_does_not_toggle(self):
        run, button, options, clock, pub = self.run_picker(already_open=True)
        self.assertIs(run(), options)
        self.assertEqual(button.clicks, 0)

    def test_delayed_picker_after_old_two_second_limit(self):
        run, button, options, clock, pub = self.run_picker(ready_at=4)
        self.assertIs(run(), options)
        self.assertEqual(button.clicks, 1)
        self.assertGreaterEqual(clock.now, 4)

    def test_timeout_fails_closed_and_redacts_query_values(self):
        run, button, options, clock, pub = self.run_picker()
        with self.assertRaisesRegex(RuntimeError, 'within 15 seconds'):
            run()
        self.assertEqual(button.clicks, 1)
        text = next(pub.artifacts_dir.glob('*.json')).read_text()
        self.assertNotIn('SECRET', text)
        self.assertNotIn('articleId=7', text)
        self.assertEqual(json.loads(text)['page']['query_keys'], ['articleId', 'token'])
        self.assertGreaterEqual(clock.now, 15)

    def test_click_error_has_redacted_diagnostic_without_retry(self):
        run, button, options, clock, pub = self.run_picker(click_error=True)
        with self.assertRaises(RuntimeError):
            run()
        self.assertEqual(button.clicks, 1)
        text = next(pub.artifacts_dir.glob('*.json')).read_text()
        self.assertNotIn('private form content', text)
        self.assertEqual(json.loads(text)['failure_type'], 'ValueError')

    def test_patch_rejects_unreviewed_implementation(self):
        with self.assertRaisesRegex(ValueError, 'Unexpected deployed'):
            patch.apply_patch('class CsdnBrowserPublisher:\n    def _open_column_picker(self, page):\n        pass\n')


if __name__ == '__main__':
    unittest.main()
