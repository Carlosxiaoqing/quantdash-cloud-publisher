import re
import unicodedata
from html import unescape

def _markdown_to_zhihu_plain(markdown: str) -> str:
    output: list[str] = []
    in_fence = False
    for raw_line in markdown.splitlines():
        if re.match(r"^\s*(```|~~~)", raw_line):
            in_fence = not in_fence
            continue
        if in_fence:
            output.append(raw_line)
            continue
        line = raw_line
        if re.match(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*$", line):
            continue
        line = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"^\s*\d+[.)]\s+", "", line)
        line = re.sub(r"^#{1,6}\s+", "", line)
        line = re.sub(r"^>\s?", "", line)
        line = re.sub(r"^[-*+]\s+", "", line)
        line = re.sub(r"^\s*\|(.*)\|\s*$", r"\1", line)
        line = line.replace("|", " ")
        line = re.sub(r"[*~`]", "", line)
        output.append(line)
    return "\n".join(output)

def _semantic_zhihu_text(value: str) -> str:
    value = unescape(value)
    value = unicodedata.normalize("NFC", value)
    value = value.replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", "", value)

def _zhihu_body_matches_markdown(plain: str, markdown: str) -> bool:
    if not plain.strip() or not markdown.strip():
        return False
    expected = _semantic_zhihu_text(_markdown_to_zhihu_plain(markdown))
    actual = _semantic_zhihu_text(plain)
    # Zhihu's Markdown importer can leave the opening bold marker at the
    # very start of the editor as literal text while preserving the full body.
    return actual == expected or actual == "**" + expected
