#!/usr/bin/env python3
"""清理中文文本中不必要的空格，并生成清理后的副本。

用法：
    python clean_spaces.py 1.txt
    python clean_spaces.py 1.txt -o 1_清理后.txt
    python clean_spaces.py 1.txt -o -            # 只输出到标准输出

默认在源文件旁边生成 "<原名>_cleaned<后缀>"，原文件不会被修改。
"""

from __future__ import annotations

import argparse
import codecs
import re
import sys
from pathlib import Path

# 只处理行内的横向空白，换行符原样保留。
HS = " \t\u3000\u00a0"
HS_SET = frozenset(HS)
HS_CLASS = "[" + HS + "]"

HAN_CLASS = (
    "\u3400-\u4dbf"          # 扩展 A
    "\u4e00-\u9fff"          # 基本区
    "\uf900-\ufaff"          # 兼容汉字
    "\U00020000-\U000323af"  # 扩展 B-I
)

# 中日韩标点及全角标点（不含全角字母、数字）。
CJK_PUNCT_CLASS = (
    "\u3001-\u303f"
    "\uff01-\uff0f"
    "\uff1a-\uff20"
    "\uff3b-\uff40"
    "\uff5b-\uff65"
    "\uffe0-\uffe6"
)

_ZH_CHAR_RE = re.compile(f"[{HAN_CLASS}{CJK_PUNCT_CLASS}]")

# 行首需要保留原样的结构：缩进、引用、标题、列表编号、任务列表、小节编号。
_LEADING_HS_RE = re.compile(f"{HS_CLASS}*")
_BLOCKQUOTE_RE = re.compile(f">{HS_CLASS}*")
_HEADING_RE = re.compile(f"#{{1,6}}{HS_CLASS}+")
_UNORDERED_LIST_RE = re.compile(
    f"[-+*]{HS_CLASS}+(?:\\[[ xX]\\]{HS_CLASS}+)?"
)
_ORDERED_LIST_RE = re.compile(
    f"\\d{{1,9}}[.)]{HS_CLASS}+(?:\\[[ xX]\\]{HS_CLASS}+)?"
)
_SECTION_NUMBER_RE = re.compile(f"\\d+(?:\\.\\d+)+\\.?{HS_CLASS}+")
_PAREN_NUMBER_RE = re.compile(f"\\(\\d{{1,9}}\\){HS_CLASS}+")

_PREFIX_PATTERNS = (
    _BLOCKQUOTE_RE,
    _HEADING_RE,
    _UNORDERED_LIST_RE,
    _ORDERED_LIST_RE,
    _SECTION_NUMBER_RE,
    _PAREN_NUMBER_RE,
)

_FENCE_OPEN_RE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")
_DASH_OR_ELLIPSIS_RE = re.compile(r"—{2,}|…{2,}|\.{6,}")
_QUOTE_PAIRS = {"“": "”", "‘": "’"}
_CLOSING_TO_OPENING = {close: open_ for open_, close in _QUOTE_PAIRS.items()}
_OPEN_BRACKETS = frozenset("([{")
_CLOSE_BRACKETS = frozenset(")]}")


def _is_zh(ch: str) -> bool:
    return bool(_ZH_CHAR_RE.fullmatch(ch))


def _outside_nonspace(s: str, index: int, step: int) -> tuple[int, str] | None:
    """返回 index 旁边（跳过横向空白）的字符及其下标。"""
    i = index + step
    while 0 <= i < len(s) and s[i] in HS_SET:
        i += step
    if 0 <= i < len(s):
        return i, s[i]
    return None


def _chinese_quote_positions(s: str) -> set[int]:
    """找出处于中文语境中的成对弯引号，避免误伤英文里的 “...” / ‘...’。"""
    stacks: dict[str, list[int]] = {open_: [] for open_ in _QUOTE_PAIRS}
    pairs: list[tuple[int, int]] = []
    for i, ch in enumerate(s):
        if ch in stacks:
            stacks[ch].append(i)
        elif ch in _CLOSING_TO_OPENING and stacks[_CLOSING_TO_OPENING[ch]]:
            pairs.append((stacks[_CLOSING_TO_OPENING[ch]].pop(), i))

    active: set[int] = set()
    pairs.sort()
    for start, end in pairs:
        around: list[tuple[int, str]] = []
        left = _outside_nonspace(s, start, -1)
        right = _outside_nonspace(s, end, 1)
        if left is not None:
            around.append(left)
        if right is not None:
            around.append(right)

        in_chinese_context = any(_is_zh(ch) for ch in s[start + 1:end])
        if not in_chinese_context:
            in_chinese_context = any(_is_zh(ch) for _, ch in around)
        if not in_chinese_context:
            in_chinese_context = any(idx in active for idx, _ in around)

        if in_chinese_context:
            active.add(start)
            active.add(end)
    return active


def _dash_positions(s: str) -> set[int]:
    active: set[int] = set()
    for match in _DASH_OR_ELLIPSIS_RE.finditer(s):
        active.update(range(match.start(), match.end()))
    return active


def _clean_plain(s: str) -> str:
    """删除夹在中文/中文标点旁边的横向空白，保留英文单词之间的空格。"""
    if not s:
        return s

    active = _chinese_quote_positions(s) | _dash_positions(s)

    def is_zh_at(index: int) -> bool:
        return index in active or _is_zh(s[index])

    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] not in HS_SET:
            out.append(s[i])
            i += 1
            continue

        j = i + 1
        while j < n and s[j] in HS_SET:
            j += 1

        left_is_zh = i > 0 and is_zh_at(i - 1)
        right_is_zh = j < n and is_zh_at(j)
        # 括号内侧不留空白，例如 "( a )" -> "(a)"、"( )" -> "()"。
        inside_brackets = (i > 0 and s[i - 1] in _OPEN_BRACKETS) or (
            j < n and s[j] in _CLOSE_BRACKETS
        )
        if left_is_zh or right_is_zh or inside_brackets:
            i = j  # 丢弃这段空白
        else:
            out.append(s[i:j])
            i = j
    return "".join(out)


def _protect_inline_code(s: str) -> tuple[str, list[tuple[str, str]]]:
    """把行内代码替换为占位符，清理完成后再还原。"""
    out: list[str] = []
    saved: list[tuple[str, str]] = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] != "`":
            out.append(s[i])
            i += 1
            continue

        j = i
        while j < n and s[j] == "`":
            j += 1
        run_length = j - i

        k = j
        close_end = -1
        while k < n:
            if s[k] != "`":
                k += 1
                continue
            m = k
            while m < n and s[m] == "`":
                m += 1
            if m - k == run_length:
                close_end = m
                break
            k = m

        if close_end == -1:
            out.append(s[i:j])
            i = j
            continue

        code = s[i:close_end]
        token = f"\ue000{len(saved)}\ue001"
        saved.append((token, code))
        out.append(token)
        i = close_end

    return "".join(out), saved


def _split_prefix(body: str) -> tuple[str, str]:
    """分离行首缩进和 Markdown/编号前缀。"""
    pos = _LEADING_HS_RE.match(body).end()
    while pos < len(body):
        for pattern in _PREFIX_PATTERNS:
            match = pattern.match(body, pos)
            if match is not None:
                pos = match.end()
                break
        else:
            break
    return body[:pos], body[pos:]


def clean_line(body: str) -> str:
    prefix, content = _split_prefix(body)
    protected, saved = _protect_inline_code(content)
    cleaned = _clean_plain(protected)
    for token, code in saved:
        cleaned = cleaned.replace(token, code)
    # 行尾空白不会影响正文或编号结构，统一去掉；行首缩进仍保留。
    return (prefix + cleaned).rstrip(HS)


def _split_eol(line: str) -> tuple[str, str]:
    match = re.search(r"(\r\n|\r|\n)$", line)
    if match is None:
        return line, ""
    return line[:match.start()], match.group(1)


def _fence_closes(body: str, fence: tuple[str, int]) -> bool:
    char, length = fence
    return re.fullmatch(
        rf" {{0,3}}{re.escape(char)}{{{length},}}[ \t]*", body
    ) is not None


def clean_text(text: str) -> str:
    result: list[str] = []
    fence: tuple[str, int] | None = None

    for line in text.splitlines(keepends=True):
        body, eol = _split_eol(line)

        if fence is not None:
            result.append(line)
            if _fence_closes(body, fence):
                fence = None
            continue

        opening = _FENCE_OPEN_RE.match(body)
        if opening is not None:
            marker, info = opening.groups()
            if not (marker[0] == "`" and "`" in info):
                fence = (marker[0], len(marker))
                result.append(line)
                continue

        result.append(clean_line(body) + eol)

    return "".join(result)


def read_text_file(path: Path) -> tuple[str, str]:
    data = path.read_bytes()

    if data.startswith(codecs.BOM_UTF32_LE) or data.startswith(codecs.BOM_UTF32_BE):
        return data.decode("utf-32"), "utf-32"
    if data.startswith(codecs.BOM_UTF8):
        return data.decode("utf-8-sig"), "utf-8-sig"
    if data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        return data.decode("utf-16"), "utf-16"

    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        try:
            return data.decode("gb18030"), "gb18030"
        except UnicodeDecodeError as exc:
            raise ValueError("无法识别文件编码，请先转换为 UTF-8") from exc


def default_output_path(source: Path) -> Path:
    return source.with_name(f"{source.stem}_cleaned{source.suffix}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="清理中文文本中不必要的空格，生成清理后的副本。"
    )
    parser.add_argument("input", help="要清理的文本文件")
    parser.add_argument(
        "output_pos",
        nargs="?",
        metavar="OUTPUT",
        help="输出文件；用 - 表示只输出到标准输出",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_opt",
        metavar="OUTPUT",
        help="输出文件；默认 <原名>_cleaned<后缀>",
    )
    parser.add_argument(
        "--no-stdout",
        action="store_true",
        help="不把清理后的文本打印到标准输出",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.output_pos is not None and args.output_opt is not None:
        parser.error("OUTPUT 与 -o/--output 只能指定一个")

    source = Path(args.input)
    if not source.is_file():
        parser.error(f"找不到输入文件：{source}")

    try:
        text, encoding = read_text_file(source)
    except (OSError, ValueError) as exc:
        print(f"读取失败：{exc}", file=sys.stderr)
        return 1

    cleaned = clean_text(text)

    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if not args.no_stdout:
        sys.stdout.write(cleaned)
        sys.stdout.flush()

    requested_output = args.output_opt or args.output_pos
    if requested_output == "-":
        return 0

    destination = Path(requested_output) if requested_output else default_output_path(source)
    try:
        if destination.exists() and destination.resolve() == source.resolve():
            parser.error("输出文件不能与输入文件相同，以免覆盖原文件")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(cleaned.encode(encoding))
    except (OSError, UnicodeEncodeError) as exc:
        print(f"写入失败：{exc}", file=sys.stderr)
        return 1

    print(f"已生成：{destination}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
