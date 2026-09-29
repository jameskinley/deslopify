import re
from dataclasses import dataclass
from pathlib import PurePath

import tree_sitter_java
import tree_sitter_python
from tree_sitter import Language, Node, Parser

from .domain import Comment


@dataclass(frozen=True)
class LanguageSpec:
    name: str
    extensions: tuple[str, ...]
    grammar: Language
    line_comment: str
    skip: re.Pattern[str]


PYTHON = LanguageSpec(
    name="python",
    extensions=(".py",),
    grammar=Language(tree_sitter_python.language()),
    line_comment="comment",
    skip=re.compile(r"^#!|^#.*coding[:=]|^#\s*((end)?region\b|noqa|type:|pragma|fmt:|pylint:|mypy:|isort:)"),
)

JAVA = LanguageSpec(
    name="java",
    extensions=(".java",),
    grammar=Language(tree_sitter_java.language()),
    line_comment="line_comment",
    skip=re.compile(r"^//\s*((end)?region\b|noinspection|language=)|NOSONAR|CHECKSTYLE|@formatter:|\$NON-NLS"),
)


@dataclass(frozen=True)
class _Found:
    node: Node
    start: int
    end: int
    trailing: bool


class TreeSitterSyntax:
    def __init__(self, languages: tuple[LanguageSpec, ...]):
        self._by_extension = {ext: spec for spec in languages for ext in spec.extensions}
        self._parsers = {spec.name: Parser(spec.grammar) for spec in languages}

    def supports(self, path: str) -> bool:
        return PurePath(path).suffix in self._by_extension

    def comments(self, path: str, source: str) -> list[Comment]:
        spec = self._by_extension[PurePath(path).suffix]
        data = source.encode()
        tree = self._parsers[spec.name].parse(data)
        found = []
        for node in _comment_nodes(tree.root_node):
            if spec.skip.search(node.text.decode()):
                continue
            start = len(data[:node.start_byte].decode())
            end = len(data[:node.end_byte].decode())
            found.append(_Found(node, start, end, _has_code_beside(source, start, end)))
        lines = source.split("\n")
        comments = []
        for group in _blocks(found, spec):
            paragraphs = None if len(group) > 1 or group[0].trailing else _paragraphs(lines, group[0].node)
            if paragraphs:
                comments += [_paragraph_comment(path, spec, lines, paragraph, group[0].node, source) for paragraph in paragraphs]
            else:
                comments.append(_comment(path, spec, group, source))
        return comments

    def without(self, source: str, comments: list[Comment]) -> str:
        if not comments:
            return source
        spec = self._by_extension[PurePath(comments[0].path).suffix]
        lines = source.split("\n")
        removed = {comment.span for comment in comments}
        edits, handled = [], set()
        for node in _comment_nodes(self._parsers[spec.name].parse(source.encode()).root_node):
            paragraphs = _paragraphs(lines, node)
            gone = {_span(lines, p) for p in paragraphs or ()} & removed
            if gone:
                handled |= gone
                edits.append(_rebuild(lines, node, [p for p in paragraphs if _span(lines, p) not in gone]))
        for comment in comments:
            if comment.span not in handled:
                edits.append(_removal(source, comment))
        for start, end, replacement in sorted(edits, reverse=True):
            source = source[:start] + replacement + source[end:]
        return source

    def is_valid(self, path: str, source: str) -> bool:
        spec = self._by_extension[PurePath(path).suffix]
        return not self._parsers[spec.name].parse(source.encode()).root_node.has_error


def _removal(source: str, comment: Comment) -> tuple[int, int, str]:
    start, end = comment.span
    if not comment.trailing:
        return _line_start(source, start), _next_line_start(source, end), ""
    if source[_line_start(source, start):start].strip():
        return len(source[:start].rstrip(" \t")), end, ""
    return start, len(source) - len(source[end:].lstrip(" \t")), ""


def _content(line: str) -> str:
    return line.strip().lstrip("*").strip()


def _paragraphs(lines: list[str], node: Node) -> list[tuple[int, int]] | None:
    first, last = node.start_point.row, node.end_point.row
    if lines[first].strip() not in ("/*", "/**") or lines[last].strip() != "*/":
        return None
    paragraphs: list[tuple[int, int]] = []
    for row in range(first + 1, last):
        if not _content(lines[row]):
            continue
        if paragraphs and paragraphs[-1][1] == row - 1:
            paragraphs[-1] = (paragraphs[-1][0], row)
        else:
            paragraphs.append((row, row))
    return paragraphs if len(paragraphs) > 1 else None


def _offset(lines: list[str], row: int) -> int:
    return sum(len(line) + 1 for line in lines[:row])


def _span(lines: list[str], paragraph: tuple[int, int]) -> tuple[int, int]:
    first, last = paragraph
    return _offset(lines, first), _offset(lines, last) + len(lines[last])


def _paragraph_comment(path: str, spec: LanguageSpec, lines: list[str], paragraph: tuple[int, int], node: Node, source: str) -> Comment:
    first, last = paragraph
    return Comment(
        path=path,
        language=spec.name,
        text=" ".join(_content(line) for line in lines[first:last + 1]),
        start_line=first + 1,
        end_line=last + 1,
        target_line=_next_code_line(source, node.end_point.row + 1),
        trailing=False,
        span=_span(lines, paragraph),
    )


def _rebuild(lines: list[str], node: Node, kept: list[tuple[int, int]]) -> tuple[int, int, str]:
    first, last = node.start_point.row, node.end_point.row
    newline = "\n" if last + 1 < len(lines) else ""
    start, end = _offset(lines, first), _offset(lines, last) + len(lines[last]) + len(newline)
    if not kept:
        return start, end, ""
    separator = next(lines[row] for row in range(first + 1, last) if not _content(lines[row]))
    body = [lines[first]]
    for index, (top, bottom) in enumerate(kept):
        body += ([separator] if index else []) + lines[top:bottom + 1]
    return start, end, "\n".join(body + [lines[last]]) + newline


def _comment_nodes(node: Node):
    if node.type.endswith("comment"):
        yield node
    for child in node.children:
        yield from _comment_nodes(child)


def _line_start(source: str, offset: int) -> int:
    return source.rfind("\n", 0, offset) + 1


def _next_line_start(source: str, offset: int) -> int:
    newline = source.find("\n", offset)
    return len(source) if newline == -1 else newline + 1


def _has_code_beside(source: str, start: int, end: int) -> bool:
    before = source[_line_start(source, start):start]
    after = source[end:_next_line_start(source, end)]
    return bool(before.strip() or after.strip())


def _blocks(found: list[_Found], spec: LanguageSpec) -> list[list[_Found]]:
    blocks: list[list[_Found]] = []
    for item in found:
        previous = blocks[-1][-1] if blocks else None
        if (previous and not item.trailing and not previous.trailing
                and item.node.type == previous.node.type == spec.line_comment
                and item.node.start_point.row == previous.node.end_point.row + 1
                and item.node.start_point.column == previous.node.start_point.column):
            blocks[-1].append(item)
        else:
            blocks.append([item])
    return blocks


def _comment(path: str, spec: LanguageSpec, block: list[_Found], source: str) -> Comment:
    first, last = block[0], block[-1]
    start_line = first.node.start_point.row + 1
    end_line = last.node.end_point.row + 1
    return Comment(
        path=path,
        language=spec.name,
        text=" ".join(_text(item.node.text.decode()) for item in block),
        start_line=start_line,
        end_line=end_line,
        target_line=start_line if first.trailing else _next_code_line(source, end_line),
        trailing=first.trailing,
        span=(first.start, last.end),
    )


def _text(raw: str) -> str:
    body = re.sub(r"^(#+|//+|/\*+)|\*+/$", "", raw.strip())
    lines = (line.strip().lstrip("*").strip() if raw.startswith("/*") else line.strip() for line in body.splitlines())
    return " ".join(line for line in lines if line)


def _next_code_line(source: str, after_line: int) -> int:
    for number, line in enumerate(source.splitlines()[after_line:], start=after_line + 1):
        if line.strip():
            return number
    return after_line


LANGUAGES = {spec.name: spec for spec in (PYTHON, JAVA)}

SYNTAX = TreeSitterSyntax(tuple(LANGUAGES.values()))


def syntax_for(names: list[str]) -> TreeSitterSyntax:
    unknown = [name for name in names if name not in LANGUAGES]
    if unknown:
        raise ValueError(f"unsupported language {', '.join(unknown)}; supported: {', '.join(LANGUAGES)}")
    return TreeSitterSyntax(tuple(LANGUAGES[name] for name in names))
