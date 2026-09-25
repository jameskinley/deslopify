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
    skip=re.compile(r"^/\*\*|^//\s*((end)?region\b|noinspection|language=)|NOSONAR|CHECKSTYLE|@formatter:|\$NON-NLS"),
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
        return [_comment(path, spec, group, source) for group in _blocks(found, spec)]

    def without(self, source: str, comments: list[Comment]) -> str:
        for comment in sorted(comments, key=lambda c: c.span[0], reverse=True):
            start, end = comment.span
            if comment.trailing:
                if source[_line_start(source, start):start].strip():
                    start = len(source[:start].rstrip(" \t"))
                else:
                    end = len(source) - len(source[end:].lstrip(" \t"))
                source = source[:start] + source[end:]
            else:
                source = source[:_line_start(source, start)] + source[_next_line_start(source, end):]
        return source

    def is_valid(self, path: str, source: str) -> bool:
        spec = self._by_extension[PurePath(path).suffix]
        return not self._parsers[spec.name].parse(source.encode()).root_node.has_error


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
