"""Wait for the blank new editor's body before its existing strict switch check."""
import ast


def patch_source(source):
    tree=ast.parse(source)
    function=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_ensure_legacy_editor')
    lines=source.splitlines(keepends=True)
    body=''.join(lines[function.lineno-1:function.end_lineno])
    if 'new_body.count() > 0' in body:return source
    title='        new_title = page.locator("textarea.cdc-article-editor__title-input:visible")'
    ready='            if new_title.count() == 1:\n                break'
    later='        location = urlparse(page.url)\n        new_body = page.locator(".cm-content[contenteditable=true]:visible")'
    if any(body.count(x)!=1 for x in (title,ready,later)):
        raise ValueError('Reviewed Tencent editor readiness anchors changed; stop')
    body=body.replace(title,title+'\n        new_body = page.locator(".cm-content[contenteditable=true]:visible")')
    body=body.replace(ready,'            if new_title.count() == 1 and new_body.count() > 0:\n                break')
    body=body.replace(later,'        location = urlparse(page.url)')
    lines[function.lineno-1:function.end_lineno]=[body]
    result=''.join(lines);ast.parse(result);return result
