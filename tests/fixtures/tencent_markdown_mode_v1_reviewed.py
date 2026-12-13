from typing import Any
from pathlib import Path
from urllib.parse import urlparse
import json,time
def _timestamp(): return "fixture"
def _normalize_editor_text(value): return value.strip()
class Publisher:
    def _prepare_markdown_editor(self, page: Any) -> None:
        # markdown-mode-ready-v1: generic contenteditable is not Markdown readiness.
        self._ensure_legacy_editor(page)
        find = '() => {\n          const visible = node => Boolean(\n            node && node.getClientRects().length &&\n            getComputedStyle(node).visibility !== \'hidden\'\n          );\n          const editors = [...document.querySelectorAll(\'.monaco-editor.overflow-guard, .monaco-editor[role="code"]\')].filter(visible);\n          const models = window.monaco?.editor?.getModels?.() || [];\n          if (editors.length === 1 && models.length === 1) {\n            return {kind: \'model\', target: models[0]};\n          }\n          const cm = [...document.querySelectorAll(\'.CodeMirror\')].filter(visible);\n          if (cm.length === 1 && cm[0].CodeMirror) {\n            return {kind: \'model\', target: cm[0].CodeMirror};\n          }\n          const inputs = [...document.querySelectorAll(\'.bytemd-editor textarea\')].filter(\n            node => visible(node) && !node.classList.contains(\'article-title\')\n              && !node.closest(\'.monaco-editor, .CodeMirror\')\n          );\n          if (inputs.length === 1) return {kind: \'textarea\', target: inputs[0]};\n          return null;\n        }'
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
                        or location.query or title.count() != 1 or rich.count() != 1
                        or title.input_value(timeout=2500).strip() or rich.inner_text(timeout=2500).strip()):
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
    def _set_editor_body(self, page: Any, value: str) -> None:
        # The textarea can be attached before the asynchronously created model.
        # It is Monaco's input buffer, not the article's content.
        find = r"""() => {
          const visible = node => Boolean(
            node && node.getClientRects().length &&
            getComputedStyle(node).visibility !== 'hidden'
          );
          const editors = [...document.querySelectorAll('.monaco-editor.overflow-guard, .monaco-editor[role="code"]')].filter(visible);
          const models = window.monaco?.editor?.getModels?.() || [];
          if (editors.length === 1 && models.length === 1) {
            return {kind: 'model', target: models[0]};
          }
          const cm = [...document.querySelectorAll('.CodeMirror')].filter(visible);
          if (cm.length === 1 && cm[0].CodeMirror) {
            return {kind: 'model', target: cm[0].CodeMirror};
          }
          const inputs = [...document.querySelectorAll('.bytemd-editor textarea')].filter(
            node => visible(node) && !node.classList.contains('article-title')
              && !node.closest('.monaco-editor, .CodeMirror')
          );
          if (inputs.length === 1) return {kind: 'textarea', target: inputs[0]};
          return null;
        }"""
        try:
            page.wait_for_function(f"() => Boolean(({find})())", timeout=45000)
        except Exception as exc:
            # Counts only: do not put article text, credentials or cookies in diagnostics.
            details = {"wait_timeout_ms": 45000, "expected_body_chars": len(value)}
            try:
                observed = page.evaluate(r"""() => {
                  const visible = node => Boolean(node && node.getClientRects().length &&
                    getComputedStyle(node).visibility !== 'hidden');
                  const count = selector => [...document.querySelectorAll(selector)].filter(visible).length;
                  const models = window.monaco?.editor?.getModels?.() || [];
                  const cm = [...document.querySelectorAll('.CodeMirror')].filter(visible);
                  const inputs = [...document.querySelectorAll('.bytemd-editor textarea')].filter(
                    node => visible(node) && !node.classList.contains('article-title') &&
                      !node.closest('.monaco-editor, .CodeMirror'));
                  return {
                    monaco_editor_count: count('.monaco-editor.overflow-guard, .monaco-editor[role="code"]'),
                    monaco_model_count: models.length,
                    codemirror_count: cm.length,
                    codemirror_ready_count: cm.filter(node => Boolean(node.CodeMirror)).length,
                    plain_textarea_count: inputs.length,
                    codemirror6_count: count('.cm-content[contenteditable=true]')
                  };
                }""")
                if isinstance(observed, dict):
                    allowed = {"monaco_editor_count", "monaco_model_count", "codemirror_count",
                               "codemirror_ready_count", "plain_textarea_count", "codemirror6_count"}
                    details.update({key: number for key, number in observed.items()
                                    if key in allowed and type(number) is int and number >= 0})
            except Exception:
                details["inspection_failed"] = True
            diagnostic = "unavailable"
            try:
                self.artifacts_dir.mkdir(parents=True, exist_ok=True)
                path = self.artifacts_dir / ("tencent-cloud-editor-readiness-" + _timestamp() + ".json")
                path.write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
                diagnostic = str(path)
            except OSError:
                details["diagnostic_write_failed"] = True
            raise RuntimeError(
                "Tencent Cloud Markdown editor did not expose a unique ready model; "
                + "readiness=" + json.dumps(details, ensure_ascii=False)
                + "; diagnostic=" + diagnostic
            ) from exc
        written = page.evaluate(
            f"""value => {{
              const editor = ({find})();
              if (!editor) throw new Error('Tencent Cloud Markdown editor changed before write');
              if (editor.kind === 'model') {{
                editor.target.setValue(value);
                return editor.target.getValue();
              }}
              const setter = Object.getOwnPropertyDescriptor(
                HTMLTextAreaElement.prototype, 'value'
              ).set;
              setter.call(editor.target, value);
              editor.target.dispatchEvent(new Event('input', {{bubbles: true}}));
              return editor.target.value;
            }}""",
            value,
        )
        if _normalize_editor_text(str(written)) != _normalize_editor_text(value):
            raise RuntimeError("Tencent Cloud article body was not written exactly")
