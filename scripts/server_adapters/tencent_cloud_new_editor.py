"""Tencent Cloud's native Markdown editor; legacy jobs keep their saved config."""
from __future__ import annotations

import re
import time
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from .tencent_cloud_browser import (
    TencentCloudBrowserPublisher, _TencentCloudDraftLoadIncomplete,
    _editor_value, _normalize_editor_text, _same_text_set,
    _validate_tencent_cloud_edit_url, _editor_body_value,
)

# Read the full CodeMirror document, including virtualized offscreen lines.
# Never fill contenteditable.innerHTML or roundtrip through the rich editor.
CM6_MODEL = r"""() => {
  const visible = n => Boolean(n && n.getClientRects().length &&
    getComputedStyle(n).visibility !== 'hidden');
  const nodes = [...document.querySelectorAll(
    '.cm-content[contenteditable=true][data-language=markdown]')].filter(visible);
  if (nodes.length !== 1) return null;
  const node = nodes[0];
  const view = node.cmTile?.view;
  if (!view || view.contentDOM !== node || !view.state?.doc ||
      typeof view.state.doc.toString !== 'function' ||
      typeof view.dispatch !== 'function') return null;
  return view;
}"""


def validate_code_fences(markdown: str) -> None:
    """Reject unlabeled/unclosed fences without changing text or code content."""
    opened = None
    for line in markdown.splitlines():
        match = re.match(r'^\s{0,3}(`{3,}|~{3,})(.*)$', line)
        if not match:
            continue
        token, info = match.groups()
        if opened is None:
            if not info.strip():
                raise ValueError('Tencent code block has no language label')
            opened = token
        elif token[0] == opened[0] and len(token) >= len(opened) and not info.strip():
            opened = None
    if opened is not None:
        raise ValueError('Tencent code block is not closed')


class TencentCloudNewEditorPublisher(TencentCloudBrowserPublisher):
    """Use only the new editor for jobs explicitly configured for write-new.

    The parent keeps draft receipts, final-click callback, one-click submission,
    platform rejection handling, and independent publication queries unchanged.
    """

    @contextmanager
    def _open_page(self):
        # The shared profile restores its previous tabs asynchronously. Never
        # navigate one of those tabs while Chromium may still restore it.
        with super()._open_page() as restored:
            page = restored.context.new_page()
            try:
                yield page
            finally:
                page.close()

    def _editor_diagnostic(self, page: Any, reason: str, started: float) -> dict:
        from urllib.parse import urlsplit, parse_qs
        location = urlsplit(page.url)
        details = {'reason': reason, 'host': location.hostname,
                   'path': location.path, 'query_keys': sorted(parse_qs(location.query)),
                   'elapsed_seconds': round(time.monotonic() - started, 2)}
        try:
            details['controls'] = page.evaluate(r"""() => {
              const visible = n => !!(n.getClientRects().length &&
                getComputedStyle(n).visibility !== 'hidden');
              const count = s => [...document.querySelectorAll(s)].filter(visible).length;
              const nodes = [...document.querySelectorAll('.cm-content')].filter(visible);
              return {ready_state: document.readyState,
                native_titles: count('textarea.cdc-article-editor__title-input'),
                legacy_titles: count('textarea.article-title'),
                markdown_nodes: nodes.length,
                markdown_models: nodes.filter(n => n.cmTile?.view?.contentDOM === n &&
                  typeof n.cmTile.view.state?.doc?.toString === 'function' &&
                  typeof n.cmTile.view.dispatch === 'function').length};
            }""")
        except Exception:
            details['inspection_failed'] = True
        try:
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            path = self.artifacts_dir / ('tencent-native-init-' + str(time.time_ns()) + '.json')
            path.write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding='utf-8')
        except (OSError, AttributeError):
            details['diagnostic_write_failed'] = True
        return details

    def _prepare_markdown_editor(self, page: Any) -> None:
        started = time.monotonic()
        try:
            self._prepare_blank_editor(page)
        except Exception as exc:
            diagnostic = self._editor_diagnostic(page, type(exc).__name__, started)
            raise RuntimeError(str(exc) + '; diagnostic=' +
                               json.dumps(diagnostic, ensure_ascii=False)) from exc

    def _prepare_blank_editor(self, page: Any) -> None:
        from urllib.parse import urlparse
        deadline = time.monotonic() + 45
        switched = False
        while time.monotonic() < deadline:
            location = urlparse(page.url)
            if (location.scheme != 'https' or location.hostname != 'cloud.tencent.com'
                    or location.path.rstrip('/') not in ('/developer/article/write-new', '/developer/article/write')
                    or location.query):
                raise RuntimeError('Expected the blank Tencent compose page; refusing editor migration')
            title = page.locator('textarea.cdc-article-editor__title-input:visible')
            if location.path.rstrip('/') == '/developer/article/write-new' and title.count() == 1:
                try:
                    body = self._new_body(page)
                except Exception:
                    body = None
                if body is not None:
                    if title.input_value().strip() or body.strip():
                        raise RuntimeError('Tencent new editor is nonblank or ambiguous; refusing overwrite')
                    # Saved account preferences may briefly mount native UI before redirecting.
                    page.wait_for_timeout(750)
                    if page.url == location.geturl() and page.evaluate(f'() => Boolean(({CM6_MODEL})())'):
                        return
                    continue
            if title.count() > 1:
                raise RuntimeError('Tencent new editor is ambiguous; refusing overwrite')
            old_title = page.locator('textarea.article-title:visible')
            old_save = page.get_by_role('button', name='保存草稿', exact=True)
            if location.path.rstrip('/') == '/developer/article/write' and old_title.count() == 1 and old_save.count() == 1:
                # A control must have mounted; missing body is not proof of blankness.
                rich = page.locator('.public-DraftEditor-content[contenteditable=true]:visible')
                ready = rich.count() == 1 or page.evaluate("() => (window.monaco?.editor?.getModels?.() || []).length === 1 || !!document.querySelector('.CodeMirror')?.CodeMirror")
                if ready:
                    if old_title.input_value().strip() or _editor_body_value(page).strip():
                        raise RuntimeError('Tencent legacy editor is nonblank; refusing migration')
                    switch = page.get_by_text('体验新版编辑器', exact=True)
                    if switched or switch.count() != 1 or not switch.is_visible():
                        raise RuntimeError('Tencent native editor switch is missing or ambiguous')
                    switch.click(timeout=5000)
                    switched = True
            page.wait_for_timeout(200)
        raise RuntimeError('Tencent native Markdown editor did not become uniquely ready')

    def _new_body(self, page: Any) -> str:
        return str(page.evaluate(f"() => {{const view=({CM6_MODEL})();"
                                "if(!view) throw Error('Unique Tencent Markdown model missing');"
                                "return view.state.doc.toString();}"))

    def _set_editor_body(self, page: Any, value: str) -> None:
        validate_code_fences(value)
        page.wait_for_function(f'() => Boolean(({CM6_MODEL})())', timeout=45000)
        written = page.evaluate(
            f"value => {{const view=({CM6_MODEL})();"
            "if(!view) throw Error('Tencent Markdown model changed before write');"
            "view.dispatch({changes:{from:0,to:view.state.doc.length,insert:value}});"
            "return view.state.doc.toString();}", value)
        if written != value:
            raise RuntimeError('Tencent new editor did not preserve full approved Markdown')

    def _verify_existing_editor_content(self, page: Any, article: Any, *, draft_details=None) -> None:
        validate_code_fences(article.body_markdown)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            title = self._maybe_first_visible(page, 'title')
            try:
                body = self._new_body(page)
            except Exception:
                body = ''
            if title is not None and _editor_value(title).strip() == article.title.strip():
                if _normalize_editor_text(body) == _normalize_editor_text(article.body_markdown):
                    return
            page.wait_for_timeout(200)
        raise _TencentCloudDraftLoadIncomplete('Tencent new editor title/full Markdown did not match approved file')

    def _load_existing_draft(self, page: Any, article: Any, edit_url: str) -> None:
        _validate_tencent_cloud_edit_url(edit_url)
        page.goto(edit_url, wait_until='domcontentloaded')
        self._ensure_logged_in(page)
        self._verify_existing_editor_content(page, article)

    def _metadata_row(self, page: Any, label: str) -> Any:
        rows = page.locator('.editor-publish-drawer__item').filter(
            has=page.locator('label.editor-publish-drawer__item-tit').filter(
                has_text=re.compile(r'^\s*' + re.escape(label) + r'\s*$')))
        if rows.count() != 1:
            raise RuntimeError('Tencent new metadata row is missing or ambiguous: ' + label)
        return rows

    def _fill_publish_settings(self, page: Any, article: Any) -> dict[str, list[str]]:
        if article.article_type != 'original' or len(article.summary) > 200:
            raise ValueError('Tencent requires original content and summary <= 200 characters')
        self._wait_visible(page, 'source_original').click()
        missing = self._select_tag_values(page, article.tags)
        self._select_keyword_values(page, article.keywords)
        # Escape closes the new drawer, so blur instead of using legacy Escape.
        self._metadata_row(page, '摘要').locator('textarea').fill(article.summary)
        self._assert_publish_title(page, article)
        return {'missing_tags': missing, 'missing_topics': []}

    def _assert_publish_settings(self, page: Any, article: Any) -> dict[str, Any]:
        self._assert_publish_title(page, article)
        tags = self._visible_texts(page, 'selected_tag')
        keywords = self._visible_texts(page, 'selected_keyword')
        summary = self._metadata_row(page, '摘要').locator('textarea').input_value().strip()
        checks = {'article_type_original': self._source_is_original(page),
                  'tags': _same_text_set(tags, article.tags),
                  'keywords': _same_text_set(keywords, article.keywords),
                  'summary': summary == article.summary.strip(),
                  'summary_within_200': len(summary) <= 200}
        if not all(checks.values()):
            raise RuntimeError('Tencent new editor metadata read-back failed: ' + str(checks))
        return {'checks': checks, 'observed': {'article_type': 'original',
                'tags': tags, 'keywords': keywords, 'summary': summary}}
