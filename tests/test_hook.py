import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import git

from deslopify import hook
from deslopify.git_repo import GitRepository

PYTHON = "# Increment i\ni += 1\n# Retry because the API is flaky\nretry()\n"
JAVA = "class A {\n    // Set the id\n    int id;\n    // Cached because lookups are slow\n    int cached;\n}\n"


def test_install_writes_an_executable_hook_that_runs_this_python(repo):
    path = hook.install(GitRepository(repo))

    assert path == repo / ".git" / "hooks" / "post-commit"
    assert os.access(path, os.X_OK)
    assert hook.MARKER in path.read_text()
    assert f'"{sys.executable}" -m deslopify run' in path.read_text()


def test_install_respects_core_hooks_path(repo):
    git(repo, "config", "core.hooksPath", "team-hooks")

    assert hook.install(GitRepository(repo)) == repo / "team-hooks" / "post-commit"


def test_install_refuses_to_overwrite_someone_elses_hook(repo):
    existing = repo / ".git" / "hooks" / "post-commit"
    existing.write_text("#!/bin/sh\necho mine\n")

    with pytest.raises(hook.HookError):
        hook.install(GitRepository(repo))
    assert existing.read_text() == "#!/bin/sh\necho mine\n"


def test_uninstall_only_removes_its_own_hook(repo):
    existing = repo / ".git" / "hooks" / "post-commit"
    existing.write_text("#!/bin/sh\necho mine\n")
    assert hook.uninstall(GitRepository(repo)) is None
    assert existing.exists()

    existing.unlink()
    path = hook.install(GitRepository(repo))
    assert hook.uninstall(GitRepository(repo)) == path
    assert not path.exists()


@pytest.mark.parametrize("commit_args", [["--", "a.py", "A.java"], ["-a"]], ids=["paths", "all"])
def test_committing_triggers_a_cleanup_commit(repo, commit_args):
    hook.install(GitRepository(repo))
    (repo / "seed.txt").write_text("seed\n")
    (repo / "a.py").write_text("")
    (repo / "A.java").write_text("")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "Seed")
    (repo / "a.py").write_text(PYTHON)
    (repo / "A.java").write_text(JAVA)

    env = os.environ | {"DESLOPIFY_JUDGE": "conftest:KeywordJudge", "PYTHONPATH": str(Path(__file__).parent)}
    subprocess.run(["git", "commit", "-q", "-m", "Add retry", *commit_args], cwd=repo, env=env, check=True, capture_output=True)

    assert git(repo, "log", "--format=%s").splitlines() == [
        "Remove 2 comments that don't add to the code", "Add retry", "Seed"]
    assert "# Increment i" not in (repo / "a.py").read_text()
    assert "// Set the id" not in (repo / "A.java").read_text()
    assert "because" in (repo / "a.py").read_text() and "because" in (repo / "A.java").read_text()
    assert git(repo, "status", "--porcelain") == ""
