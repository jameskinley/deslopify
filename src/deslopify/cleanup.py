import logging
from dataclasses import replace

from .domain import CleanupReport, CommentJudge, CommentSyntax, Repository, Revision, Verdict

TRAILER = "Deslopify"
LOG = logging.getLogger(__name__)


class Cleanup:
    def __init__(self, repo: Repository, syntax: CommentSyntax, judge: CommentJudge, threshold: float, subject: str | None = None):
        self._repo = repo
        self._syntax = syntax
        self._judge = judge
        self._threshold = threshold
        self._subject = subject

    @property
    def threshold(self) -> float:
        return self._threshold

    def run(self, commit: bool = True) -> CleanupReport | None:
        head = self._repo.head()
        if self._should_skip(head):
            return None
        return self._clean(head, commit)

    def replay(self, since: Revision, commit: bool = True) -> CleanupReport | None:
        if self._repo.operation_in_progress():
            return None
        head = self._repo.head()
        return self._clean(Revision(head.sha, since.parents[:1], "", name=f"{since.sha[:7]}^..{head.sha[:7]}"), commit)

    def _clean(self, revision: Revision, commit: bool) -> CleanupReport:
        kept, removed, skipped, edits = [], [], [], {}
        for path, source, verdicts in self._judged(revision):
            useless = [v for v in verdicts if not v.keep]
            kept += [v for v in verdicts if v.keep]
            if not useless:
                continue
            if self._repo.has_uncommitted_changes(path):
                LOG.warning("%s: skipped %d comment(s) because the file has uncommitted changes", path, len(useless))
                skipped += useless
                continue
            cleaned = self._syntax.without(source, [v.comment for v in useless])
            if not self._still_valid(path, source, cleaned):
                LOG.warning("%s: skipped %d comment(s) because removing them would stop the file parsing", path, len(useless))
                skipped += useless
                continue
            removed += useless
            edits[path] = cleaned
        report = CleanupReport(revision, tuple(kept), tuple(removed), tuple(skipped))
        if commit and edits:
            for path, content in edits.items():
                self._repo.write(path, content)
            report = replace(report, commit=self._repo.commit(list(edits), self.message(report)))
        return report

    def review(self, revision: Revision) -> CleanupReport:
        verdicts = [verdict for _, _, judged in self._judged(revision) for verdict in judged]
        return CleanupReport(revision, tuple(v for v in verdicts if v.keep), tuple(v for v in verdicts if not v.keep), ())

    def _judged(self, revision: Revision):
        for path, added in self._repo.added_lines(revision).items():
            if self._syntax.supports(path):
                source = self._repo.show(revision, path)
                yield path, source, [self._judge_comment(c, source) for c in self._syntax.comments(path, source) if set(c.lines) <= added]

    def message(self, report: CleanupReport) -> str:
        count = len(report.removed)
        short = report.source.label
        locations = [f"{v.comment.path}:{v.comment.start_line}" for v in report.removed]
        width = max(map(len, locations))
        lines = [
            self._subject.format(count=count) if self._subject
            else f"Remove {_plural(count, 'comment')} that {'doesn' if count == 1 else 'don'}'t add to the code",
            "",
            f"deslopify judged these comments, added in {short}, as not useful:",
            "",
            *(f"  {location:<{width}}  {v.usefulness:.2f}  {shorten(v.comment.text)}" for location, v in zip(locations, report.removed)),
            "",
            f"Kept {_plural(len(report.kept), 'comment')}. Threshold {self._threshold:.2f}, {self._judge.description}.",
            "Run `git revert <this commit>` to restore them.",
            "",
            f"{TRAILER}: {short}",
        ]
        return "\n".join(lines)

    def _should_skip(self, head: Revision) -> bool:
        return (len(head.parents) > 1
                or head.message.startswith("Squashed commit of the following:")
                or f"\n{TRAILER}: " in f"\n{head.message}"
                or "\nThis reverts commit " in f"\n{head.message}"
                or self._repo.operation_in_progress())

    def _judge_comment(self, comment, source: str) -> Verdict:
        usefulness = self._judge.usefulness(comment, source)
        return Verdict(comment, usefulness, keep=usefulness > self._threshold)

    def _still_valid(self, path: str, source: str, cleaned: str) -> bool:
        return self._syntax.is_valid(path, cleaned) or not self._syntax.is_valid(path, source)


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def shorten(text: str, width: int = 72) -> str:
    return text if len(text) <= width else text[:width - 1] + "…"
