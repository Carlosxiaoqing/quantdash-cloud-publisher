"""Preserve literal inline-code characters during strict Zhihu content verification."""
import ast


def patch_source(source, function_name='_markdown_to_zhihu_plain'):
    marker = '        line = re.sub(r"!\\[([^\\]]*)\\]\\([^)]+\\)", r"\\1", line)'
    restore = '        output.append(line)'
    tree = ast.parse(source)
    if function_name not in ('_markdown_to_zhihu_plain','_markdown_to_tencent_plain'):
        raise ValueError('Unsupported content normalizer')
    function = next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==function_name)
    lines = source.splitlines(keepends=True)
    body = ''.join(lines[function.lineno-1:function.end_lineno])
    if 'inline_literals' in body:
        return source
    if body.count(marker)!=1 or body.count(restore)!=1:
        raise ValueError('Reviewed Zhihu normalization anchors changed; stop')
    protection = '''        # Inline code is literal: SQL wildcards, multiplication and pipes
        # must survive Markdown decoration removal.
        inline_literals = {}
        sentinel = "\\ue000"
        while sentinel in line:
            sentinel += "\\ue000"

        def protect_inline(match):
            key = sentinel + str(len(inline_literals)) + "\\ue001"
            inline_literals[key] = match.group(2)
            return key

        line = re.sub(r"(`+)(.*?)\\1", protect_inline, line)
'''
    body = body.replace(marker,protection+marker)
    body = body.replace(restore,'''        for key, literal in inline_literals.items():
            line = line.replace(key, literal)
'''+restore)
    lines[function.lineno-1:function.end_lineno]=[body]
    result=''.join(lines)
    ast.parse(result)
    return result
