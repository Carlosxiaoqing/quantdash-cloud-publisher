from typing import Any
import json
from pathlib import Path

def _normalize_editor_text(value):
    return value.strip()

def _timestamp():
    return "fixture"

class Publisher:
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
            page.wait_for_function(f"() => Boolean(({find})())", timeout=15000)
        except Exception as exc:
            raise RuntimeError("Tencent Cloud Markdown editor did not expose a unique ready model") from exc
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
