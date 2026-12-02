"""把 OCR 出来的纯文本笔记整理成较美观的 Markdown。

规则（只处理尚未手写 Markdown 的文本）：
- 丢掉只有标点/括号的残留行（例如截图边缘的「}」「】」）；
- 以「1. / 1、」开头的段落保留编号，没有编号的多段要点自动编号成有序列表；
- 列表项以冒号引出说明时，把冒号前的要点加粗；
- 英文标识符、函数调用、数组区间、算式等包成行内代码；
- 第一段短标题转成三级标题；
- 同一列表项被 OCR 折行的内容接回去。
"""
from __future__ import annotations

import re

_NUMBERED = re.compile(r"^\s*(\d{1,2})\s*[.、．)）]\s*(.*)$")
_JUNK = re.compile(r"^[^\w\u4e00-\u9fff]+$")
_HEADING_MAX = 24

# 顺序有讲究：先匹配整段算式/调用/区间，再匹配零散标识符
_CODE_RE = re.compile(
    "|".join(
        [
            r"[A-Za-z_]\w*\s*[／/]\s*[（(][^（）()\n]{1,24}[）)]",
            r"[A-Za-z_]\w*\s*[（(][^（）()\n]{0,40}[）)]",
            r"\[\s*[^\[\]\n]{1,30}\s*\]",
            r"[A-Za-z_]\w*\s*=\s*-?\d+",
            r"[A-Za-z_]\w*\s*[-－]\s*\d+",
            r"[A-Za-z_][A-Za-z0-9_]{1,}",
        ]
    )
)


def _normalize_code(token: str) -> str:
    token = (
        token.replace("（", "(")
        .replace("）", ")")
        .replace("，", ", ")
        .replace("－", "-")
        .replace("／", "/")
    )
    token = re.sub(r"\s*,\s*", ", ", token)
    return re.sub(r"\s+", " ", token).strip()


def _mark_code(text: str) -> str:
    return _CODE_RE.sub(lambda m: "`" + _normalize_code(m.group(0)) + "`", text)


def _bold_lead(text: str) -> str:
    m = re.match(r"^([^：:。！？，,；;]{2,30})[：:]", text)
    if not m:
        return text
    return f"**{m.group(1).strip()}**" + text[m.end(1):]


def _collect_items(text: str) -> list[str]:
    """按行收集要点：丢弃仅有标点的残留行，把 OCR 折行续接到上一条。"""
    items: list[str] = []
    in_numbered = False
    for raw in text.splitlines():
        ln = raw.strip()
        if not ln:
            in_numbered = False
            items.append("")
            continue
        if _JUNK.match(ln):
            continue
        numbered = bool(_NUMBERED.match(ln))
        prev = items[-1] if items else ""
        # 续行：仍在编号项内，或上一行较长且没有句末标点（OCR 折行）
        continuation = (
            bool(prev)
            and not numbered
            and (
                in_numbered
                or (len(prev) >= 20 and not re.search(r"[。！？；!?]$", prev))
            )
        )
        if continuation:
            items[-1] = prev + ln
        else:
            items.append(ln)
            in_numbered = numbered
    while items and items[0] == "":
        items.pop(0)
    while items and items[-1] == "":
        items.pop()
    return items


def beautify(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    # 已经手写过 Markdown 的内容原样保留
    if re.search(r"\*\*|`|^#{1,6}\s", text, re.M):
        return text

    items = _collect_items(text)
    if not items:
        return ""

    has_number = any(_NUMBERED.match(it) for it in items)
    out: list[str] = []
    start = 0

    # 第一段是短标题（不带编号、不以句末标点结尾）时转成三级标题
    if len(items) >= 2:
        head = items[0]
        if (
            len(head) <= _HEADING_MAX
            and not _NUMBERED.match(head)
            and not re.search(r"[。！？；：:，,]$", head)
        ):
            out.append("### " + head)
            start = 1

    body_items = [it for it in items[start:] if it]
    counter = 0
    for item in body_items:
        m = _NUMBERED.match(item)
        if m:
            counter = int(m.group(1))
            body = m.group(2).strip()
            out.append(f"{counter}. {_mark_code(_bold_lead(body))}")
            continue
        # 多条并列要点：没编号就自动补上，保持和截图一致的列表样式
        if has_number or len(body_items) >= 2:
            counter += 1
            out.append(f"{counter}. {_mark_code(_bold_lead(item))}")
        else:
            out.append(_mark_code(_bold_lead(item)))
    return "\n".join(out)
