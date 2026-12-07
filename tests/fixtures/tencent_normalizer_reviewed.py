import re
import unicodedata
from html import unescape

def _markdown_to_tencent_plain(markdown: str) -> str:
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
        # Tencent renders ordered-list markers through <ol>/<li> structure but
        # omits the generated numbers from getDraftDetail.plain. Strip only a
        # marker present in the original Markdown line so numbered headings
        # such as "### 1. 结论" remain significant.
        line = re.sub(r"^\s*\d+[.)]\s+", "", line)
        line = re.sub(r"^#{1,6}\s+", "", line)
        line = re.sub(r"^>\s?", "", line)
        line = re.sub(r"^[-*+]\s+", "", line)
        line = re.sub(r"^\s*\|(.*)\|\s*$", r"\1", line)
        line = line.replace("|", "")
        line = re.sub(r"[*~`]", "", line)
        output.append(line)
    return "\n".join(output)

def _semantic_tencent_text(value: str) -> str:
    value = unescape(value)
    value = unicodedata.normalize("NFC", value)
    value = value.replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", "", value)
