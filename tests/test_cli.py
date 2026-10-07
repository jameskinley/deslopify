from importlib.metadata import version

import pytest
from conftest import commit_file, git

from deslopify.cli import main


def test_version_flag_prints_the_installed_version(capsys):
    with pytest.raises(SystemExit) as exit:
        main(["--version"])

    assert exit.value.code == 0
    assert capsys.readouterr().out == f"deslopify {version('deslopify')}\n"


PYTHON = "# Increment i\ni += 1\n# Retry because the API is flaky\nretry()\n"


@pytest.fixture
def check(repo, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    monkeypatch.setenv("DESLOPIFY_JUDGE", "conftest:KeywordJudge")

    def run():
        assert main(["check"]) == 0
        return capsys.readouterr().out

    return run


def rows(output):
    return [line.split(None, 3) for line in output.splitlines()]


def test_check_shows_every_added_comment_with_its_score_in_a_table(repo, check):
    commit_file(repo, "a.py", PYTHON)

    output = check()

    assert "Threshold 0.50 (default)" in output
    assert ["Score", "Decision", "Location", "Comment"] in rows(output)
    assert ["0.10", "remove", "a.py:1", "Increment i"] in rows(output)
    assert ["0.90", "keep", "a.py:3", "Retry because the API is flaky"] in rows(output)
    assert "1 kept, 1 to remove." in output


def test_check_shows_the_configured_threshold(repo, check):
    git(repo, "config", "deslopify.threshold", "0.95")
    commit_file(repo, "a.py", PYTHON)

    output = check()

    assert "Threshold 0.95 (deslopify.threshold)" in output
    assert ["0.90", "remove", "a.py:3", "Retry because the API is flaky"] in rows(output)


def test_check_includes_comments_in_files_it_would_skip(repo, check):
    commit_file(repo, "a.py", PYTHON)
    (repo / "a.py").write_text(PYTHON + "x = 1\n")

    output = check()

    assert ["0.10", "skip", "a.py:1", "Increment i"] in rows(output)
    assert "1 kept, 0 to remove, 1 skipped" in output
