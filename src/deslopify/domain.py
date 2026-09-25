from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Comment:
    path: str
    language: str
    text: str
    start_line: int
    end_line: int
    target_line: int
    trailing: bool
    span: tuple[int, int]


class CommentSyntax(Protocol):
    def supports(self, path: str) -> bool: ...
    def comments(self, path: str, source: str) -> list[Comment]: ...
    def without(self, source: str, comments: list[Comment]) -> str: ...
    def is_valid(self, path: str, source: str) -> bool: ...


class CommentJudge(Protocol):
    description: str
    threshold: float

    def usefulness(self, comment: Comment, source: str) -> float: ...
