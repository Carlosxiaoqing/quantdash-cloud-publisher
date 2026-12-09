"""Keep strict editor selection; bound cold-load waiting and save safe diagnostics."""
import ast


def patch_source(source):
    tree = ast.parse(source)
    function = next(n for n in ast.walk(tree)
                    if isinstance(n, ast.FunctionDef) and n.name == '_set_editor_body')
    lines = source.splitlines(keepends=True)
    body = ''.join(lines[function.lineno - 1:function.end_lineno])
    if 'tencent-cloud-editor-readiness-' in body:
        return source
    wait = 'page.wait_for_function(f"() => Boolean(({find})())", timeout=15000)'
    error = '''        except Exception as exc:
            raise RuntimeError("Tencent Cloud Markdown editor did not expose a unique ready model") from exc'''
    if body.count(wait) != 1 or body.count(error) != 1:
        raise ValueError('Reviewed Tencent body readiness anchors changed; stop')
    body = body.replace(wait, wait.replace('15000', '45000'))
    replacement = '''        except Exception as exc:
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
            ) from exc'''
    body = body.replace(error, replacement)
    lines[function.lineno - 1:function.end_lineno] = [body]
    result = ''.join(lines)
    ast.parse(result)
    return result
