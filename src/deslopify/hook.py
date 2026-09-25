import sys
from pathlib import Path

from .git_repo import GitRepository

MARKER = "# installed by deslopify"


class HookError(Exception):
    pass


def hook_path(repo: GitRepository) -> Path:
    hooks = repo.config("core.hooksPath")
    directory = repo.root / Path(hooks).expanduser() if hooks else repo.git_dir / "hooks"
    return directory / "post-commit"


def script(python: str = sys.executable) -> str:
    return f'#!/bin/sh\n{MARKER}\nexec "{python}" -m deslopify run\n'


def install(repo: GitRepository) -> Path:
    path = hook_path(repo)
    if path.exists() and MARKER not in path.read_text():
        raise HookError(f"{path} already exists and wasn't written by deslopify; add `{sys.executable} -m deslopify run` to it instead")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(script())
    path.chmod(path.stat().st_mode | 0o111)
    return path


def uninstall(repo: GitRepository) -> Path | None:
    path = hook_path(repo)
    if path.exists() and MARKER in path.read_text():
        path.unlink()
        return path
    return None
