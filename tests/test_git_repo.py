from conftest import commit_file, git

from deslopify.git_repo import GitRepository


def test_commit_accepts_a_message_longer_than_the_argument_limit(repo):
    commit_file(repo, "a.py", "x = 1\n")
    (repo / "a.py").write_text("x = 2\n")
    message = "Remove comments\n\n" + "\n".join(f"  a.py:{i}  0.10  a comment that restates the code" for i in range(40000))

    GitRepository(repo).commit(["a.py"], message)

    assert git(repo, "log", "-1", "--format=%B").strip() == message.strip()
