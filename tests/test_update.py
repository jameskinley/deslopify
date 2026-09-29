from conftest import commit_file, git

from deslopify import cli, update


def tag(repo, *names):
    commit_file(repo, "a.txt", "a\n")
    for name in names:
        git(repo, "tag", name)


def test_latest_release_is_the_highest_version_tag(repo):
    tag(repo, "v1.2.0", "v1.10.0", "v1.3.0", "latest", "v2.0.0-rc1")

    assert update.latest_release(str(repo)) == (1, 10, 0)


def test_no_release_tags_means_no_latest_release(repo):
    tag(repo, "latest")

    assert update.latest_release(str(repo)) is None


def test_check_reports_a_newer_release(repo, capsys, monkeypatch):
    tag(repo, "v99.0.0")
    monkeypatch.setattr(update, "source", lambda: str(repo))

    assert cli.main(["update", "--check"]) == 0
    assert "deslopify 99.0.0 is available" in capsys.readouterr().out


def test_check_reports_up_to_date(repo, capsys, monkeypatch):
    tag(repo, "v1.0.0")
    monkeypatch.setattr(update, "source", lambda: str(repo))

    assert cli.main(["update", "--check"]) == 0
    assert "is up to date" in capsys.readouterr().out


def test_update_refuses_to_replace_an_editable_install(repo, capsys, monkeypatch):
    tag(repo, "v99.0.0")
    monkeypatch.setattr(update, "source", lambda: str(repo))
    monkeypatch.setattr(update, "install", lambda url, release: (_ for _ in ()).throw(AssertionError("installed")))

    assert cli.main(["update"]) == 1
    assert "editable" in capsys.readouterr().out
