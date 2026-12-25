#!/usr/bin/env python3
"""为中文文本补上必要的空格，并生成处理后的副本。

用法：
    python add_spaces.py 1.txt
    python add_spaces.py 1.txt -o 1_加空格.txt
    python add_spaces.py 1.txt -o -            # 只输出到标准输出

默认在源文件旁边生成 "<原名>_spaced<后缀>"，原文件不会被修改。
"""

from __future__ import annotations

import argparse
import codecs
import re
import sys
from pathlib import Path

HS = " \t\u3000\u00a0"
HS_SET = frozenset(HS)
HS_CLASS = "[" + HS + "]"

HAN_CLASS = (
    "\u3400-\u4dbf"          # 扩展 A
    "\u4e00-\u9fff"          # 基本区
    "\uf900-\ufaff"          # 兼容汉字
    "\U00020000-\U000323af"  # 扩展 B-I
)
HAN_RE = re.compile(f"[{HAN_CLASS}]")

# 行内代码占位符使用私用区字符，按“西文单词”对待。
_PLACEHOLDER_CLASS = "\ue000-\uf8ff"

_FENCE_OPEN_RE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")

_LEADING_HS_RE = re.compile(f"^{HS_CLASS}*")
_HEADING_PREFIX_RE = re.compile(r"^(#{1,6})(?=[^\s#])")
_NUMBER_PREFIX_RE = re.compile(
    r"^(?:"
    r"\(\d{1,9}\)"              # (1)
    r"|\d{1,9}\)"               # 1)
    r"|\d{1,9}\.(?!\d)"         # 1. （后面不能紧跟数字，避免切开小数）
    r"|(?:\d+\.)+\d+\.?"        # 1.2 / 1.2.3 / 1.2.
    r")"
)

_HAN = f"[{HAN_CLASS}]"
_WORD = f"[0-9A-Za-z{_PLACEHOLDER_CLASS}]"


def _fence_closes(body: str, fence: tuple[str, int]) -> bool:
    char, length = fence
    return re.fullmatch(
        rf" {{0,3}}{re.escape(char)}{{{length},}}[ \t]*", body
    ) is not None


def _split_eol(line: str) -> tuple[str, str]:
    match = re.search(r"(\r\n|\r|\n)$", line)
    if match is None:
        return line, ""
    return line[:match.start()], match.group(1)


def _protect_inline_code(s: str) -> tuple[str, list[tuple[str, str]]]:
    """把行内代码替换为单字符占位符，处理完成后再还原。"""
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

        token = chr(0xE000 + len(saved))
        saved.append((token, s[i:close_end]))
        out.append(token)
        i = close_end

    return "".join(out), saved


def _add_prefix_spaces(body: str) -> str:
    """给行首缺少空格的标题、编号补一个空格。"""
    leading = _LEADING_HS_RE.match(body).group()
    rest = body[len(leading):]
    prefix = leading

    while rest:
        heading = _HEADING_PREFIX_RE.match(rest)
        if heading is not None:
            marker = heading.group(1)
            prefix += marker + " "
            rest = rest[heading.end():]
            continue

        number = _NUMBER_PREFIX_RE.match(rest)
        if number is not None and number.end() < len(rest):
            following = rest[number.end()]
            if following in HS_SET or HAN_RE.fullmatch(following):
                # 编号后已经紧跟空白则不动；紧跟汉字才补空格。
                if following not in HS_SET:
                    prefix += number.group() + " "
                    rest = rest[number.end():]
                    continue
            elif following.isascii() and following.isalnum():
                prefix += number.group() + " "
                rest = rest[number.end():]
                continue
        break

    return prefix + rest


def add_spaces_line(body: str) -> str:
    body = _add_prefix_spaces(body)
    protected, saved = _protect_inline_code(body)

    # 中文与西文字母、数字之间各补一个空格；已有空格的地方不会重复添加。
    protected = re.sub(rf"({_HAN})({_WORD})", r"\1 \2", protected)
    protected = re.sub(rf"({_WORD})({_HAN})", r"\1 \2", protected)
    # 让 C++、C# 这类以符号结尾的词也能和后面的中文分开。
    protected = re.sub(
        rf"([A-Za-z][A-Za-z0-9]*[+#]+)({_HAN})", r"\1 \2", protected
    )

    for token, code in saved:
        protected = protected.replace(token, code)
    return protected


def add_spaces_text(text: str) -> str:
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

        result.append(add_spaces_line(body) + eol)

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
    return source.with_name(f"{source.stem}_spaced{source.suffix}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="为中文文本补上必要的空格，生成处理后的副本。"
    )
    parser.add_argument("input", help="要处理的文本文件")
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
        help="输出文件；默认 <原名>_spaced<后缀>",
    )
    parser.add_argument(
        "--no-stdout",
        action="store_true",
        help="不把处理后的文本打印到标准输出",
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

    spaced = add_spaces_text(text)

    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if not args.no_stdout:
        sys.stdout.write(spaced)
        sys.stdout.flush()

    requested_output = args.output_opt or args.output_pos
    if requested_output == "-":
        return 0

    destination = Path(requested_output) if requested_output else default_output_path(source)
    try:
        if destination.exists() and destination.resolve() == source.resolve():
            parser.error("输出文件不能与输入文件相同，以免覆盖原文件")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(spaced.encode(encoding))
    except (OSError, UnicodeEncodeError) as exc:
        print(f"写入失败：{exc}", file=sys.stderr)
        return 1

    print(f"已生成：{destination}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
