import os
import re
import subprocess
from pathlib import Path

from .domain import Revision

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
IN_PROGRESS = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")


class GitRepository:
    def __init__(self, root: Path):
        self.root = Path(root)

    @classmethod
    def discover(cls, cwd: Path | None = None) -> "GitRepository":
        return cls(Path(_git(cwd or Path.cwd(), "rev-parse", "--show-toplevel").strip()))

    def git(self, *args: str, input: str | None = None) -> str:
        return _git(self.root, *args, input=input)

    @property
    def git_dir(self) -> Path:
        return Path(self.git("rev-parse", "--absolute-git-dir").strip())

    def config(self, key: str) -> str | None:
        result = subprocess.run(["git", "config", "--get", key], cwd=self.root, capture_output=True, text=True, env=_env())
        return result.stdout.strip() if result.returncode == 0 else None

    def head(self) -> Revision:
        return self.revision("HEAD")

    def revision(self, ref: str) -> Revision:
        sha, parents, message = self.git("log", "-1", "--format=%H%x00%P%x00%B", ref, "--").split("\x00", 2)
        return Revision(sha, tuple(parents.split()), message)

    def staged(self) -> Revision:
        head = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=self.root, capture_output=True, text=True, env=_env())
        return Revision("", (head.stdout.strip(),) if head.returncode == 0 else (), "")

    def operation_in_progress(self) -> bool:
        return any((self.git_dir / name).exists() for name in IN_PROGRESS)

    def added_lines(self, revision: Revision) -> dict[str, set[int]]:
        base = revision.parents[0] if revision.parents else EMPTY_TREE
        compare = [base, revision.sha] if revision.sha else ["--cached", base]
        diff = self.git("-c", "core.quotePath=false", "diff", "--unified=0", "--no-color", "--no-ext-diff", "-M", *compare)
        added: dict[str, set[int]] = {}
        path = None
        for line in diff.splitlines():
            if line.startswith("+++ "):
                path = None if line == "+++ /dev/null" else line[len("+++ b/"):]
            elif path and (hunk := HUNK.match(line)):
                start, count = int(hunk[1]), int(hunk[2] or 1)
                added.setdefault(path, set()).update(range(start, start + count))
        return added

    def show(self, revision: Revision, path: str) -> str:
        return self.git("show", f"{revision.sha}:{path}")

    def has_uncommitted_changes(self, path: str) -> bool:
        return bool(self.git("status", "--porcelain", "--", path).strip())

    def write(self, path: str, content: str) -> None:
        (self.root / path).write_bytes(content.encode())

    def commit(self, paths: list[str], message: str) -> str:
        self.git("commit", "--quiet", "--no-verify", "--file", "-", "--", *paths, input=message)
        return self.git("rev-parse", "HEAD").strip()


def _env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if key != "GIT_INDEX_FILE"} | {"DESLOPIFY_SKIP": "1"}


def _git(cwd: Path, *args: str, input: str | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, input=input, check=True, capture_output=True, text=True, env=_env()).stdout
