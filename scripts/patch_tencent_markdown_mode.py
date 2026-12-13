"""Require a unique supported Markdown model before reporting editor readiness."""
import ast
import hashlib


def patch_source(source):
    tree = ast.parse(source)
    prepare = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_prepare_markdown_editor')
    setter = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_set_editor_body')
    previous = ast.get_source_segment(source, prepare)
    if 'markdown-mode-ready-v2' in previous:
        return source
    reviewed = '''def _prepare_markdown_editor(self, page: Any) -> None:
        self._ensure_legacy_editor(page)
        switch = page.get_by_text("切换到Markdown编辑器", exact=True)
        if switch.count() and switch.first.is_visible():
            switch.first.click()
        self._wait_visible(page, "body", timeout=15000)'''
    reviewed_v1_sha256 = 'ef8cb046a8b672014e2676e0409f55e84be6577be0a1ecbbdfe13501ba2918f0'
    if previous != reviewed and hashlib.sha256(previous.encode()).hexdigest() != reviewed_v1_sha256:
        raise ValueError('Reviewed Tencent Markdown preparation changed; stop')
    find_node = next(n for n in setter.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'find' for t in n.targets))
    find = ast.literal_eval(find_node.value)
    if "editors.length === 1 && models.length === 1" not in find or "inputs.length === 1" not in find:
        raise ValueError('Reviewed strict Markdown selection changed; stop')
    replacement = '''    def _prepare_markdown_editor(self, page: Any) -> None:
        # markdown-mode-ready-v2: generic contenteditable is not Markdown readiness.
        self._ensure_legacy_editor(page)
        find = FIND_LITERAL
        deadline = time.monotonic() + 45
        switched = False
        while time.monotonic() < deadline:
            if page.evaluate(f"() => Boolean(({find})())"):
                return
            switch = page.get_by_text("切换到Markdown编辑器", exact=True)
            count = switch.count()
            if count > 1:
                raise RuntimeError("Tencent Cloud Markdown mode switch is ambiguous")
            if not switched and count == 1 and switch.first.is_visible():
                location = urlparse(page.url)
                title = page.locator("textarea.article-title:visible")
                rich = page.locator(".public-DraftEditor-content[contenteditable='true']:visible")
                if (location.scheme != "https" or location.hostname != "cloud.tencent.com"
                        or location.path.rstrip("/") not in ("/developer/article/write", "/developer/article/write-new")
                        or location.query):
                    raise RuntimeError("Tencent Cloud refused Markdown switch on a nonblank or unverified editor")
                title_count, rich_count = title.count(), rich.count()
                if title_count > 1 or rich_count > 1:
                    raise RuntimeError("Tencent Cloud blank editor controls are ambiguous")
                if title_count != 1 or rich_count != 1:
                    # The switch/title can render before the rich editor mounts.
                    # Stay on this same page; do not switch, fill or fail early.
                    page.wait_for_timeout(200)
                    continue
                if title.input_value(timeout=2500).strip() or rich.inner_text(timeout=2500).strip():
                    raise RuntimeError("Tencent Cloud refused Markdown switch on a nonblank or unverified editor")
                occupied = page.evaluate(r"""() => {
                  const visible = n => Boolean(n && n.getClientRects().length && getComputedStyle(n).visibility !== 'hidden');
                  return (window.monaco?.editor?.getModels?.() || []).length > 0 ||
                    [...document.querySelectorAll('.monaco-editor, .CodeMirror, .bytemd-editor textarea')].some(visible);
                }""")
                if occupied:
                    raise RuntimeError("Tencent Cloud Markdown model is ambiguous; no mode switch performed")
                switch.first.click(timeout=5000)
                switched = True
            page.wait_for_timeout(200)
        details = {"phase": "markdown_mode_prepare", "wait_timeout_ms": 45000,
                   "switch_clicked": switched, "url_path": urlparse(page.url).path}
        try:
            observed = page.evaluate(r"""() => {
              const visible = n => Boolean(n && n.getClientRects().length && getComputedStyle(n).visibility !== 'hidden');
              const count = s => [...document.querySelectorAll(s)].filter(visible).length;
              return {monaco_model_count:(window.monaco?.editor?.getModels?.() || []).length,
                monaco_root_count:count('.monaco-editor'), codemirror_count:count('.CodeMirror'),
                rich_text_count:count('.public-DraftEditor-content[contenteditable=true]')};
            }""")
            if isinstance(observed, dict):
                details.update({k:v for k,v in observed.items()
                                if k in ('monaco_model_count','monaco_root_count','codemirror_count','rich_text_count')
                                and type(v) is int and v >= 0})
        except Exception:
            details["inspection_failed"] = True
        diagnostic = "unavailable"
        try:
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            path = self.artifacts_dir / ("tencent-cloud-markdown-mode-" + _timestamp() + ".json")
            path.write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
            diagnostic = str(path)
        except OSError:
            details["diagnostic_write_failed"] = True
        raise RuntimeError("Tencent Cloud Markdown mode did not become uniquely writable; "
                           + json.dumps(details, ensure_ascii=False) + "; diagnostic=" + diagnostic)
'''.replace('FIND_LITERAL', repr(find))
    lines = source.splitlines(keepends=True)
    lines[prepare.lineno-1:prepare.end_lineno] = [replacement]
    result = ''.join(lines)
    ast.parse(result)
    return result
