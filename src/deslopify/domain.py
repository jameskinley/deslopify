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

    @property
    def lines(self) -> range:
        return range(self.start_line, self.end_line + 1)


@dataclass(frozen=True)
class Verdict:
    comment: Comment
    usefulness: float
    keep: bool


@dataclass(frozen=True)
class Revision:
    sha: str
    parents: tuple[str, ...]
    message: str
    name: str = ""

    @property
    def label(self) -> str:
        return self.name or (self.sha[:7] if self.sha else "the staged changes")


@dataclass(frozen=True)
class CleanupReport:
    source: Revision
    kept: tuple[Verdict, ...]
    removed: tuple[Verdict, ...]
    skipped: tuple[Verdict, ...]
    commit: str | None = None


class CommentSyntax(Protocol):
    def supports(self, path: str) -> bool: ...
    def comments(self, path: str, source: str) -> list[Comment]: ...
    def without(self, source: str, comments: list[Comment]) -> str: ...
    def is_valid(self, path: str, source: str) -> bool: ...


class CommentJudge(Protocol):
    description: str
    threshold: float

    def usefulness(self, comment: Comment, source: str) -> float: ...


class Repository(Protocol):
    def head(self) -> Revision: ...
    def revision(self, ref: str) -> Revision: ...
    def staged(self) -> Revision: ...
    def operation_in_progress(self) -> bool: ...
    def added_lines(self, revision: Revision) -> dict[str, set[int]]: ...
    def show(self, revision: Revision, path: str) -> str: ...
    def has_uncommitted_changes(self, path: str) -> bool: ...
    def write(self, path: str, content: str) -> None: ...
    def commit(self, paths: list[str], message: str) -> str: ...
