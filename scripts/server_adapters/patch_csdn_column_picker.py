"""Patch only CSDN's picker readiness wait and sanitized failure diagnostics."""
import ast
import textwrap

PATCH_ID = 'csdn-column-picker-readiness-r1'
METHOD_SOURCE = '''    def _open_column_picker(self, page: Any) -> Any:
        started = time.monotonic()
        failure = None
        try:
            options = self._maybe_first_visible(page, "column_options")
            if options is not None:
                return options
            # Click once: clicking again could close a slowly opening picker.
            self._first_visible(page, "column_add").click()
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline:
                options = self._maybe_first_visible(page, "column_options")
                if options is not None:
                    return options
                page.wait_for_timeout(100)
        except Exception as error:
            failure = type(error).__name__
        parsed = urlparse(page.url)
        diagnostic = {
            "stage": "column_picker_open",
            "elapsed_ms": round((time.monotonic() - started) * 1000),
            "failure_type": failure,
            "page": {"host": parsed.hostname, "path": parsed.path,
                     "query_keys": sorted(parse_qs(parsed.query))},
            "controls": {},
        }
        for field in ("column_add", "column_options", "column_editor"):
            try:
                diagnostic["controls"][field] = {
                    "visible": self._maybe_first_visible(page, field) is not None
                }
            except Exception as error:
                diagnostic["controls"][field] = {"error_type": type(error).__name__}
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        stamp = _timestamp()
        output = self.artifacts_dir / f"csdn-column-picker-open-error-{stamp}.json"
        # Do not capture query values, form values, cookies or page HTML.
        output.write_text(json.dumps(diagnostic, ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError(
            "CSDN category column picker did not open within 15 seconds; "
            f"diagnostic={output}"
        )
'''


def apply_patch(source: str) -> str:
    tree = ast.parse(source)
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'CsdnBrowserPublisher']
    if len(classes) != 1:
        raise ValueError('Expected one CSDN publisher class')
    methods = [n for n in classes[0].body if isinstance(n, ast.FunctionDef) and n.name == '_open_column_picker']
    if len(methods) != 1:
        raise ValueError('Expected one CSDN column picker method')
    method = methods[0]
    lines = source.splitlines(keepends=True)
    original = ''.join(lines[method.lineno - 1:method.end_lineno])
    if original.rstrip() == METHOD_SOURCE.rstrip():
        return source
    expected = '''    def _open_column_picker(self, page: Any) -> Any:
        options = self._maybe_first_visible(page, "column_options")
        if options is not None:
            return options
        self._first_visible(page, "column_add").click()
        for _ in range(20):
            options = self._maybe_first_visible(page, "column_options")
            if options is not None:
                return options
            page.wait_for_timeout(100)
        raise RuntimeError("CSDN category column picker did not open")
'''
    if original.rstrip() != expected.rstrip():
        raise ValueError('Unexpected deployed picker implementation; inspect before patching')
    result = ''.join(lines[:method.lineno - 1]) + METHOD_SOURCE + ''.join(lines[method.end_lineno:])
    ast.parse(result)
    return result
