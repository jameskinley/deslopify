import subprocess

import pytest


def git(root, *args) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


def commit_file(root, path, content, message="Work"):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content)
    git(root, "add", path)
    git(root, "commit", "-q", "-m", message)


class KeywordJudge:
    """Keeps comments that explain themselves with "because"."""

    description = "keyword judge"
    threshold = 0.5

    def usefulness(self, comment, source):
        return 0.9 if "because" in comment.text else 0.1


@pytest.fixture(autouse=True)
def isolated_git_config(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "commit.gpgsign", "false")
    return tmp_path


class ExplodingJudge(KeywordJudge):
    def usefulness(self, comment, source):
        raise RuntimeError("the judge exploded")


class SegfaultingJudge(KeywordJudge):
    def usefulness(self, comment, source):
        import faulthandler

        faulthandler._sigsegv()
