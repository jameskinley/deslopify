from conftest import KeywordJudge, commit_file, git

from deslopify.cleanup import Cleanup
from deslopify.git_repo import GitRepository
from deslopify.syntax import SYNTAX

PYTHON = "# Increment i\ni += 1\n# Retry because the API is flaky\nretry()\n"
JAVA = "class A {\n    // Set the id\n    int id;\n    // Cached because lookups are slow\n    int cached;\n}\n"


def cleanup(root, **kwargs):
    return Cleanup(GitRepository(root), SYNTAX, KeywordJudge(), threshold=0.5).run(**kwargs)


def test_removes_useless_added_comments_in_a_follow_up_commit(repo):
    (repo / "A.java").write_text(JAVA)
    git(repo, "add", "A.java")
    commit_file(repo, "a.py", PYTHON, "Add retry")
    user_commit = git(repo, "rev-parse", "HEAD").strip()

    report = cleanup(repo)

    assert sorted(v.comment.text for v in report.removed) == ["Increment i", "Set the id"]
    assert len(report.kept) == 2
    assert git(repo, "rev-parse", "HEAD~1").strip() == user_commit
    assert (repo / "a.py").read_text() == "i += 1\n# Retry because the API is flaky\nretry()\n"
    assert "// Set the id" not in (repo / "A.java").read_text()
    diff = git(repo, "diff", "HEAD~1", "HEAD", "--unified=0")
    assert not [line for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
    assert git(repo, "status", "--porcelain") == ""


def test_commit_message_explains_each_removal(repo):
    commit_file(repo, "a.py", PYTHON)
    user_commit = git(repo, "rev-parse", "--short", "HEAD").strip()

    cleanup(repo)

    message = git(repo, "log", "-1", "--format=%B")
    assert message.startswith("Remove 1 comment that doesn't add to the code")
    assert "a.py:1  0.10  Increment i" in message
    assert "Kept 1 comment. Threshold 0.50, keyword judge." in message
    assert message.strip().endswith(f"Deslopify: {user_commit}")


def test_only_comments_added_in_the_commit_are_judged(repo):
    commit_file(repo, "a.py", "# Increment i\ni += 1\n")
    commit_file(repo, "a.py", "# Increment i\ni += 1\n# Decrement j\nj -= 1\n")

    report = cleanup(repo)

    assert [v.comment.text for v in report.removed] == ["Decrement j"]
    assert (repo / "a.py").read_text() == "# Increment i\ni += 1\nj -= 1\n"


def test_files_with_uncommitted_changes_are_skipped_and_staged_work_is_kept(repo):
    (repo / "b.py").write_text("# Set b\nb = 1\n")
    git(repo, "add", "b.py")
    commit_file(repo, "a.py", PYTHON)
    (repo / "a.py").write_text(PYTHON + "more = 1\n")
    (repo / "staged.txt").write_text("staged\n")
    git(repo, "add", "staged.txt")

    report = cleanup(repo)

    assert {v.comment.path for v in report.skipped} == {"a.py"}
    assert [v.comment.text for v in report.removed] == ["Set b"]
    assert git(repo, "show", "--name-only", "--format=", "HEAD").split() == ["b.py"]
    assert (repo / "a.py").read_text() == PYTHON + "more = 1\n"
    assert "A  staged.txt" in git(repo, "status", "--porcelain")


def test_no_commit_when_nothing_is_removed(repo):
    commit_file(repo, "a.py", "# Retry because the API is flaky\nretry()\n")
    head = git(repo, "rev-parse", "HEAD")

    report = cleanup(repo)

    assert report.commit is None and not report.removed
    assert git(repo, "rev-parse", "HEAD") == head


def test_dry_run_changes_nothing(repo):
    commit_file(repo, "a.py", PYTHON)
    head = git(repo, "rev-parse", "HEAD")

    report = cleanup(repo, commit=False)

    assert [v.comment.text for v in report.removed] == ["Increment i"]
    assert git(repo, "rev-parse", "HEAD") == head
    assert (repo / "a.py").read_text() == PYTHON


def test_skips_its_own_commits(repo):
    commit_file(repo, "a.py", PYTHON)
    cleanup(repo)

    assert cleanup(repo) is None


def test_skips_merge_commits(repo):
    commit_file(repo, "base.txt", "base\n")
    git(repo, "switch", "-q", "-c", "feature")
    commit_file(repo, "a.py", PYTHON)
    git(repo, "switch", "-q", "main")
    commit_file(repo, "other.txt", "other\n")
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge feature", "feature")

    assert cleanup(repo) is None


def test_skips_while_a_rebase_is_in_progress(repo):
    commit_file(repo, "a.py", PYTHON)
    (repo / ".git" / "rebase-merge").mkdir()

    assert cleanup(repo) is None


def test_reverting_a_cleanup_restores_the_comments(repo):
    commit_file(repo, "a.py", PYTHON)
    cleanup(repo)
    git(repo, "revert", "--no-edit", "HEAD")

    assert cleanup(repo) is None
    assert (repo / "a.py").read_text() == PYTHON


def test_subject_and_languages_come_from_git_config(repo):
    from deslopify import cli

    git(repo, "config", "deslopify.subject", "chore: remove {count} redundant comments")
    git(repo, "config", "deslopify.languages", "python")
    (repo / "A.java").write_text(JAVA)
    git(repo, "add", "A.java")
    commit_file(repo, "a.py", PYTHON)

    report = cli.cleanup(GitRepository(repo), KeywordJudge()).run()

    assert [v.comment.text for v in report.removed] == ["Increment i"]
    assert "// Set the id" in (repo / "A.java").read_text()
    assert git(repo, "log", "-1", "--format=%s") == "chore: remove 1 redundant comments\n"


def test_unknown_language_in_config_is_an_error(repo):
    import pytest

    from deslopify import cli

    git(repo, "config", "deslopify.languages", "python,cobol")
    with pytest.raises(ValueError, match="cobol"):
        cli.cleanup(GitRepository(repo), KeywordJudge())


def replay(root, since, threshold, **kwargs):
    repo = GitRepository(root)
    return Cleanup(repo, SYNTAX, KeywordJudge(), threshold=threshold).replay(repo.revision(since), **kwargs)


def test_replay_removes_comments_that_a_higher_threshold_no_longer_keeps(repo):
    commit_file(repo, "seed.txt", "seed\n")
    commit_file(repo, "a.py", PYTHON)
    first = git(repo, "rev-parse", "HEAD").strip()
    cleanup(repo)
    commit_file(repo, "b.py", "# Cached because lookups are slow\ncache = {}\n")

    report = replay(repo, first, threshold=0.95)

    assert sorted(v.comment.text for v in report.removed) == ["Cached because lookups are slow", "Retry because the API is flaky"]
    assert (repo / "a.py").read_text() == "i += 1\nretry()\n"
    assert (repo / "b.py").read_text() == "cache = {}\n"


def test_replay_leaves_comments_added_before_the_given_commit(repo):
    commit_file(repo, "a.py", "# Old note\nx = 1\n")
    commit_file(repo, "a.py", "# Old note\nx = 1\n# New note\ny = 2\n")
    second = git(repo, "rev-parse", "HEAD").strip()

    report = replay(repo, second, threshold=0.5)

    assert [v.comment.text for v in report.removed] == ["New note"]
    assert (repo / "a.py").read_text() == "# Old note\nx = 1\ny = 2\n"


def test_replay_from_the_first_commit(repo):
    commit_file(repo, "a.py", PYTHON)
    root = git(repo, "rev-parse", "HEAD").strip()

    report = replay(repo, root, threshold=0.5)

    assert [v.comment.text for v in report.removed] == ["Increment i"]


def test_replay_commit_names_the_range_and_is_not_cleaned_again(repo):
    commit_file(repo, "seed.txt", "seed\n")
    commit_file(repo, "a.py", PYTHON)
    first = git(repo, "rev-parse", "--short", "HEAD").strip()
    commit_file(repo, "b.py", "# Set b\nb = 1\n")
    head = git(repo, "rev-parse", "--short", "HEAD").strip()

    replay(repo, first, threshold=0.5)

    message = git(repo, "log", "-1", "--format=%B")
    assert f"added in {first}^..{head}, as not useful" in message
    assert message.strip().endswith(f"Deslopify: {first}^..{head}")
    assert cleanup(repo) is None


def test_replay_check_changes_nothing(repo):
    commit_file(repo, "a.py", PYTHON)
    root = git(repo, "rev-parse", "HEAD").strip()
    head = git(repo, "rev-parse", "HEAD")

    report = replay(repo, root, threshold=0.5, commit=False)

    assert [v.comment.text for v in report.removed] == ["Increment i"]
    assert git(repo, "rev-parse", "HEAD") == head and (repo / "a.py").read_text() == PYTHON
