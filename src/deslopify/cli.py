import argparse
import importlib
import os
import subprocess
import sys
import time
from importlib.metadata import version

from . import hook, logs, update
from .cleanup import Cleanup, shorten
from .domain import CleanupReport, CommentJudge
from .git_repo import GitRepository
from .syntax import SYNTAX, syntax_for


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="deslopify", description="Remove newly added comments that don't add to the code.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('deslopify')}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("install", help="install the post-commit hook in this repository and download the model")
    commands.add_parser("uninstall", help="remove the post-commit hook")
    checks = commands.add_parser("check", help="show the score of every comment the last commit, a given commit or the staged changes add; changes nothing")
    target = checks.add_mutually_exclusive_group()
    target.add_argument("commit", nargs="?", help="the commit to check (default: the last commit, exactly as the hook would)")
    target.add_argument("--staging", "--staged", action="store_true", help="check the staged changes instead")
    commands.add_parser("run", help="clean up the last commit (what the hook runs)")
    replays = commands.add_parser("replay", help="re-judge every comment added from <commit> to HEAD at the current threshold, removing the useless ones in one new commit")
    replays.add_argument("commit", help="the first commit to re-judge")
    replays.add_argument("--check", action="store_true", help="only show what would be removed; change nothing")
    updates = commands.add_parser("update", help="update deslopify to the latest release on its remote")
    updates.add_argument("--check", action="store_true", help="only report whether an update is available")
    args = parser.parse_args(argv)
    if args.command == "update":
        return update_to_latest(check_only=args.check)
    repo = GitRepository.discover()
    log_path = logs.start(repo.git_dir)
    started = time.perf_counter()
    logs.LOG.info("%s started (deslopify %s)", args.command, version("deslopify"))
    try:
        code = COMMANDS[args.command](repo, args)
    except Exception as error:
        logs.LOG.exception("%s failed after %.1fs", args.command, time.perf_counter() - started)
        if args.command != "run":
            raise
        print(f"deslopify: skipped this commit ({error}); details in {log_path}", file=sys.stderr)
        return 0
    logs.LOG.info("%s finished in %.1fs", args.command, time.perf_counter() - started)
    return code


def update_to_latest(check_only: bool) -> int:
    current, url = update.installed(), update.source()
    try:
        latest = update.latest_release(url)
    except subprocess.CalledProcessError as error:
        print(f"deslopify: couldn't read releases from {url}: {error.stderr.strip()}", file=sys.stderr)
        return 1
    if latest is None or latest <= current:
        print(f"deslopify {update.label(current)} is up to date")
        return 0
    if check_only:
        print(f"deslopify {update.label(latest)} is available (installed: {update.label(current)}); run `deslopify update`")
        return 0
    if update.is_editable():
        print(f"deslopify {update.label(latest)} is available, but this is an editable install; update its checkout with git instead")
        return 1
    print(f"Updating deslopify {update.label(current)} → {update.label(latest)}…", flush=True)
    update.install(url, latest)
    return subprocess.run([sys.executable, "-m", "deslopify", "--version"]).returncode


def install(repo: GitRepository, args: argparse.Namespace) -> int:
    try:
        path = hook.install(repo)
    except hook.HookError as error:
        print(f"deslopify: {error}", file=sys.stderr)
        return 1
    print(f"Installed {path}")
    judge = make_judge()
    if hasattr(judge, "load"):
        print("Loading the model (downloads about 1.7 GB the first time)…")
        judge.load()
    return 0


def uninstall(repo: GitRepository, args: argparse.Namespace) -> int:
    path = hook.uninstall(repo)
    print(f"Removed {path}" if path else "No deslopify hook installed")
    return 0


def check(repo: GitRepository, args: argparse.Namespace) -> int:
    judge = make_judge()
    cleaner = cleanup(repo, judge)
    if args.staging:
        report = cleaner.review(repo.staged())
    elif args.commit:
        try:
            revision = repo.revision(args.commit)
        except subprocess.CalledProcessError:
            print(f"deslopify: {args.commit} isn't a commit in this repository", file=sys.stderr)
            return 1
        report = cleaner.review(revision)
    else:
        report = cleaner.run(commit=False)
    _record(repo, judge, report, "check")
    _log_report(report)
    if report is None:
        print("Nothing to check: the last commit is a merge, revert or deslopify commit, or a rebase or merge is in progress.\n"
              "To check something else, run `deslopify check <commit>` or `deslopify check --staging`.")
        return 0
    _print_table(repo, cleaner, report)
    return 0


def replay(repo: GitRepository, args: argparse.Namespace) -> int:
    judge = make_judge()
    cleaner = cleanup(repo, judge)
    try:
        since = repo.revision(args.commit)
    except subprocess.CalledProcessError:
        print(f"deslopify: {args.commit} isn't a commit in this repository", file=sys.stderr)
        return 1
    report = cleaner.replay(since, commit=not args.check)
    _record(repo, judge, report, "replay")
    _log_report(report)
    if report is None:
        print("deslopify: a rebase, merge, cherry-pick or revert is in progress; finish it first", file=sys.stderr)
        return 1
    if args.check:
        _print_table(repo, cleaner, report)
    elif report.commit:
        print(f"Removed {len(report.removed)} comment(s) in {report.commit[:7]}; `git revert {report.commit[:7]}` to undo")
    else:
        print(f"Nothing to remove in {report.source.label}")
    _print_skipped(report)
    return 0


def _print_table(repo: GitRepository, cleaner: Cleanup, report: CleanupReport) -> None:
    origin = "deslopify.threshold" if repo.config("deslopify.threshold") else "default"
    print(f"Comments added in {report.source.label}. Threshold {cleaner.threshold:.2f} ({origin}): comments scoring above it are kept.\n")
    decisions = [(v, "keep") for v in report.kept] + [(v, "remove") for v in report.removed] + [(v, "skip") for v in report.skipped]
    if not decisions:
        print("No new comments.")
        return
    decisions.sort(key=lambda d: (d[0].comment.path, d[0].comment.start_line))
    print(_table(("Score", "Decision", "Location", "Comment"),
                 [(f"{v.usefulness:.2f}", decision, f"{v.comment.path}:{v.comment.start_line}", shorten(v.comment.text, 80))
                  for v, decision in decisions]))
    summary = f"\n{len(report.kept)} kept, {len(report.removed)} to remove"
    if report.skipped:
        summary += f", {len(report.skipped)} skipped (the file has uncommitted changes or wouldn't parse; see .git/deslopify/deslopify.log)"
    print(summary + ".")


def _table(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]

    def line(cells) -> str:
        return "  ".join(cell.ljust(width) for cell, width in zip(cells, widths)).rstrip()

    return "\n".join([line(header), line(["-" * width for width in widths]), *map(line, rows)])


def run(repo: GitRepository, args: argparse.Namespace) -> int:
    if os.environ.get("DESLOPIFY_SKIP") == "1":
        logs.LOG.info("skipped: DESLOPIFY_SKIP is set")
        return 0
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    judge = make_judge()
    report = cleanup(repo, judge).run()
    _record(repo, judge, report, "run")
    _log_report(report)
    if report and report.commit:
        short = report.commit[:7]
        print(f"deslopify: removed {len(report.removed)} comment(s) in {short}; `git revert {short}` to undo")
    if report:
        _print_skipped(report)
    return 0


def cleanup(repo: GitRepository, judge: CommentJudge) -> Cleanup:
    threshold = float(repo.config("deslopify.threshold") or judge.threshold)
    languages = repo.config("deslopify.languages")
    syntax = syntax_for([name.strip() for name in languages.split(",")]) if languages else SYNTAX
    return Cleanup(repo, syntax, judge, threshold, subject=repo.config("deslopify.subject"))


def make_judge() -> CommentJudge:
    plugin = os.environ.get("DESLOPIFY_JUDGE")
    if plugin:
        module, _, name = plugin.partition(":")
        return getattr(importlib.import_module(module), name)()
    from .laya_judge import LayaJudge

    return LayaJudge()


def _record(repo: GitRepository, judge: CommentJudge, report: CleanupReport | None, command: str) -> None:
    telemetry = getattr(judge, "telemetry", None)
    if report and telemetry and telemetry.calls:
        telemetry.append_summary(repo.git_dir / "deslopify" / "telemetry.jsonl", command=command, version=version("deslopify"),
                                 judge=judge.description, kept=len(report.kept), removed=len(report.removed))


def _log_report(report: CleanupReport | None) -> None:
    if report is None:
        logs.LOG.info("nothing to do: HEAD is a merge, revert or deslopify commit, or an operation is in progress")
        return
    judged = len(report.kept) + len(report.removed) + len(report.skipped)
    logs.LOG.info("%s: judged %d comments: kept %d, removed %d%s%s", report.source.label, judged, len(report.kept),
                  len(report.removed), f", skipped {len(report.skipped)}" if report.skipped else "",
                  f", cleanup commit {report.commit[:7]}" if report.commit else "")


def _print_skipped(report: CleanupReport) -> None:
    for path in sorted({v.comment.path for v in report.skipped}):
        print(f"deslopify: skipped {path}; the reason is in .git/deslopify/deslopify.log", file=sys.stderr)


COMMANDS = {"install": install, "uninstall": uninstall, "check": check, "run": run, "replay": replay}
