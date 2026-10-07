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


def check_with(capsys, *args):
    code = main(["check", *args])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_check_a_given_commit(repo, check, capsys):
    commit_file(repo, "a.py", PYTHON)
    first = git(repo, "rev-parse", "--short", "HEAD").strip()
    commit_file(repo, "b.py", "# Set b\nb = 1\n")

    code, output = check_with(capsys, first)

    assert code == 0
    assert f"Comments added in {first}." in output
    assert ["0.10", "remove", "a.py:1", "Increment i"] in rows(output)
    assert not any(row[2:3] == ["b.py:1"] for row in rows(output))


def test_check_suggests_alternatives_when_the_last_commit_is_a_deslopify_commit(repo, check, capsys):
    commit_file(repo, "a.py", PYTHON)
    main(["run"])

    code, output = check_with(capsys)
    assert "deslopify check <commit>" in output and "deslopify check --staging" in output

    code, output = check_with(capsys, "HEAD~1")
    assert ["0.10", "remove", "a.py:1", "Increment i"] in rows(output)


@pytest.mark.parametrize("flag", ["--staging", "--staged"])
def test_check_the_staged_changes(repo, check, capsys, flag):
    commit_file(repo, "seed.txt", "seed\n")
    (repo / "a.py").write_text(PYTHON)
    git(repo, "add", "a.py")
    (repo / "a.py").write_text(PYTHON + "# Unstaged note\nz = 1\n")

    code, output = check_with(capsys, flag)

    assert code == 0
    assert "Comments added in the staged changes." in output
    assert ["0.10", "remove", "a.py:1", "Increment i"] in rows(output)
    assert "Unstaged note" not in output


def test_check_staged_changes_before_the_first_commit(repo, check, capsys):
    (repo / "a.py").write_text(PYTHON)
    git(repo, "add", "a.py")

    code, output = check_with(capsys, "--staging")

    assert ["0.90", "keep", "a.py:3", "Retry because the API is flaky"] in rows(output)


def test_check_an_unknown_commit(repo, check, capsys):
    commit_file(repo, "a.py", PYTHON)

    code, output = check_with(capsys, "notacommit")

    assert code == 1
    assert "notacommit isn't a commit in this repository" in output


def test_replay_check_shows_the_range_as_a_table(repo, check, capsys):
    commit_file(repo, "seed.txt", "seed\n")
    commit_file(repo, "a.py", PYTHON)
    first = git(repo, "rev-parse", "--short", "HEAD").strip()

    code = main(["replay", first, "--check"])
    output = capsys.readouterr().out

    assert code == 0
    assert f"Comments added in {first}^..{first}." in output
    assert ["0.10", "remove", "a.py:1", "Increment i"] in rows(output)
    assert (repo / "a.py").read_text() == PYTHON


def test_replay_an_unknown_commit(repo, check, capsys):
    commit_file(repo, "a.py", PYTHON)

    assert main(["replay", "notacommit"]) == 1
    assert "notacommit isn't a commit in this repository" in capsys.readouterr().err
