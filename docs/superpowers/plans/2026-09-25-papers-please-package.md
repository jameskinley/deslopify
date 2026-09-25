# papers-please package — Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the tuned POC into an installable tool. After each commit you make, it creates a second commit that removes the comments you just added that aren't useful, and the commit message says why each was removed.

**Architecture:** A small ports-and-adapters layout.
- The pure domain (comments, verdicts, the clean-up use case) depends only on two interfaces: something that finds and removes comments in a language, and something that judges them.
- Laya, git and Python's `tokenize` are adapters behind those interfaces.
- The research tooling moves to `research/` and uses the same Laya adapter as the product, so the prompt is defined once.

**Tech Stack:** Python ≥3.10, `laya` 0.3.20 (`typed-decisions` checkpoint), stdlib `tokenize`/`argparse`/`subprocess`, pytest, and hatchling for the build.

---

## How I read the request

- **"Commit what's already there, then another commit with the useless comments removed"** is the hook's behaviour. Your commit goes in untouched. papers-please then adds a follow-up commit that only deletes comments. If I've read this wrong, it changes the hook type (see below), so please say.
- **Git hook, not a Claude hook.** A `post-commit` hook is the better fit for a user:

| | git `post-commit` | Claude hook (e.g. PostToolUse on Edit/Write) |
|---|---|---|
| Two-commit flow you asked for | natural | no commit boundary to hook on |
| Covers | every author, human or AI | only code Claude writes |
| Audit trail / "show why we removed it" | commit message with a score per comment | changes happen silently mid-session |
| Undo | `git revert <sha>` | none built in |
| Rewrites history | never; it adds a commit | n/a |

  It also fits your rule against force-pushing and rebasing, because nothing is amended.

## Behaviour (MVP)

On `git commit`, the hook runs `papers-please run`:

1. **Guards: exit quietly if any of these hold.**
   - `PAPERS_PLEASE_SKIP=1` is set.
   - HEAD is a papers-please commit (it has the `Papers-Please:` trailer). This stops it triggering itself.
   - HEAD is a merge commit.
   - A rebase, merge, cherry-pick or revert is in progress.
2. **Find the comments to judge.** For each `.py` file changed in HEAD, find the comments whose lines were all *added* in that commit. Existing comments are never touched.
   - Consecutive full-line comments count as one block.
   - Tool directives are never judged: shebang, encoding, `noqa`, `type:`, `pragma`, `fmt:`, `pylint:` and `mypy:`.
3. **Judge each comment** with the tuned Laya prompt and keep it if its usefulness is above the threshold (default 0.5).
4. **Remove the rest**, but only in files with no uncommitted changes; other files are skipped with a warning. Before writing, it checks that the cleaned file still parses with `ast.parse`.
5. **Commit the edited files only** (`git commit -- <paths>`), so anything else you have staged stays staged:

   ```
   Remove 2 comments that don't add to the code

   papers-please judged these comments, added in 1a2b3c4, as not useful:

     src/billing.py:14  0.21  Increment the retry counter
     src/billing.py:31  0.34  Changed this to use a set instead of a list

   Kept 3 comments. Threshold 0.50, model typed-decisions.
   Run `git revert <this commit>` to restore them.

   Papers-Please: 1a2b3c4
   ```
6. **Never fail your commit.** Any error prints a one-line warning and exits 0, because your commit has already been made.

The CLI is `papers-please`:
- `install` / `uninstall` writes or removes `post-commit`. It respects `core.hooksPath`, refuses to overwrite a hook it didn't write, pins the absolute path of the executable, and pre-downloads the model (about 1.7 GB) so the first commit isn't slow.
- `check [paths…]` is a dry run: it prints each comment with its score and a keep/remove decision, and changes nothing. You'd use it to build trust or to tune the threshold.
- `run` is the hook entry point.

Config comes from git and the environment, so there's no new file format: `git config papers-please.threshold 0.6`, and `PAPERS_PLEASE_SKIP=1 git commit …` for a one-off skip.

Telemetry: each run appends one line to `$GIT_DIR/papers-please/telemetry.jsonl`. It holds the comments judged and removed, p50/p95 ms, load ms, device, model and version. It stays local and is never committed.

## Architecture

```
pyproject.toml                      # package metadata, `papers-please` console script, pytest config
src/papers_please/
  domain.py        # Comment, Verdict, CleanupReport (frozen dataclasses)
                   # CommentJudge and CommentSyntax protocols (the two ports)
  cleanup.py       # Cleanup use case: find → judge → remove → commit; also builds the commit message
  python_syntax.py # CommentSyntax for .py: tokenize-based extraction, directive filter, removal, ast check
  laya_judge.py    # LayaPrompt (question + state builder + model), DEFAULT_PROMPT (the tuned one), LayaJudge
  telemetry.py     # the Laya hook from the POC, plus a per-run summary writer
  git_repo.py      # GitRepository: the only module that runs git
  hook.py          # install/uninstall: hook path resolution, marker, script template
  cli.py           # argparse wiring; builds the real adapters and hands them to Cleanup
research/
  approaches.py  experiment.py  ensembles.py   # grid + runner, rebuilt on LayaPrompt/LayaJudge
  data/comments.json  data/context_pairs.json
  telemetry/experiments.jsonl
tests/
  test_python_syntax.py   # extraction, blocks, trailing comments, directives, removal round-trips
  test_cleanup.py         # use case against a fake judge and a temporary git repo
  test_hook.py            # install/uninstall, hooksPath, refusing foreign hooks, recursion guard
  test_accuracy.py        # @pytest.mark.model: DEFAULT_PROMPT still scores ≥90/100 (replaces app.py)
```

The dependencies only point inwards: `cli` → `cleanup` → `domain` ← adapters. The use case never imports laya or runs git; it gets both through its constructor. That lets `test_cleanup.py` use a fake judge and a real temporary repo, and keeps swapping the judge (another checkpoint, an LLM) to one adapter.

How the POC maps across:

| POC | Package |
|---|---|
| `DecisionBox` | the `CommentJudge` port |
| `LayaProvider` | `LayaJudge` |
| `approaches.CURRENT` | `laya_judge.DEFAULT_PROMPT` |
| `app.py`'s assertions | `test_accuracy.py` |
| `Ensemble`, the grid, windows and formats | stay in `research/` (YAGNI for the product) |

Core types (sketch):

```python
@dataclass(frozen=True)
class Comment:
    path: str
    text: str            # marker stripped; a block's lines joined
    start_line: int      # 1-based, inclusive
    end_line: int
    trailing: bool       # shares its line with code
    target_line: int     # the code line it describes

@dataclass(frozen=True)
class Verdict:
    comment: Comment
    usefulness: float
    keep: bool

class CommentSyntax(Protocol):
    extensions: tuple[str, ...]
    def comments(self, path: str, source: str) -> list[Comment]: ...
    def without(self, source: str, comments: list[Comment]) -> str: ...

class CommentJudge(Protocol):
    def usefulness(self, comment: Comment, source: str) -> float: ...
```

`LayaPrompt.state` takes a `Comment` and the file's source. The shipped prompt uses the comment-only JSON state that scored 90/100. The research grid expresses its formats and context windows as other `state` functions over the same types, so there's one prompt definition and no second code path.

## Tasks

Each task ends with its tests passing and one commit. The work starts from `main` after merging `prompt-tuning` in (a merge, not a rebase).

### Task 0: Merge `prompt-tuning` into `main`
- [ ] `git switch main && git merge --no-ff prompt-tuning`, then branch `package` for this work.

### Task 1: Package skeleton and moving the research code
- [ ] Add `pyproject.toml` (hatchling, `requires-python >=3.10`, deps `laya==0.3.20`, dev extra `pytest`, the `papers-please = papers_please.cli:main` script, and the pytest `model` marker).
- [ ] Move `data/`, `telemetry/experiments.jsonl` and `experiment.py`, `ensembles.py`, `approaches.py`, `cases.py` into `research/`, and delete `app.py`, `decision_box.py` and `laya_provider.py`.
- [ ] `pip install -e ".[dev]"`, then check that `python -m research.experiment "typed-decisions/ab-i0a0b1/json/none"` still prints 90/100.
- [ ] Commit: "Restructure as a package; move experiments to research/".

### Task 2: Domain and Python syntax adapter
- [ ] Write `test_python_syntax.py` first. It covers:
  - a full-line comment above code, which gets `target_line` = the next code line
  - consecutive comments merged into one block
  - a trailing comment
  - `#` inside strings and f-strings, which isn't a comment
  - directives being skipped
  - removal of a full-line block (the lines are deleted)
  - removal of a trailing comment (the code is kept and trailing spaces are stripped)
  - the cleaned output still parsing
- [ ] Implement `domain.py` and `python_syntax.py` to pass them.
- [ ] Commit.

### Task 3: Laya judge and telemetry
- [ ] Move the tuned question and comment-only state into `laya_judge.py` as `DEFAULT_PROMPT`, and add `LayaJudge`. `telemetry.py` gains the per-run summary.
- [ ] Rebuild `research/approaches.py` on `LayaPrompt`.
- [ ] Write `test_accuracy.py` (marked `model`): run the research dataset through `LayaJudge(DEFAULT_PROMPT)` and assert ≥90/100 at the 0.5 threshold.
- [ ] `pytest -m model` passes at 90/100. Commit.

### Task 4: Git adapter and the clean-up use case
- [ ] Write `test_cleanup.py` against temporary repos and a fake judge that scores by keyword. It covers:
  - only added comments are judged
  - a file with uncommitted changes is skipped, and other staged work stays staged
  - the cleanup commit contains only comment deletions
  - the message lists path:line, score and text, and has the trailer
  - no commit is made when nothing is removed
  - the initial commit (no parent) works
  - merge commits and in-progress rebases are skipped
  - a papers-please commit at HEAD is skipped
- [ ] Implement `git_repo.py` (it gets added line ranges from `git diff --unified=0 <parent> <sha>`) and `cleanup.py`.
- [ ] Commit.

### Task 5: CLI and hook installer
- [ ] Write `test_hook.py`: installing into a temporary repo writes an executable `post-commit` with the marker and an absolute path; `core.hooksPath` is respected; a foreign hook is refused; uninstall only removes our own hook.
- [ ] Add an end-to-end test: install, commit a file with one redundant and one useful comment, and assert the two commits. It uses the fake judge through a test-only environment switch; I'll also check it once by hand with the real model.
- [ ] Implement `hook.py` and `cli.py` (`install`, `uninstall`, `check`, `run`). Commit.

### Task 6: README
- [ ] Cover install (`pipx install git+…` then `papers-please install`), what happens on commit, `check`, config, how to undo, and the limitations below. Commit.

## Limitations to state plainly in the README

- **Python only in the MVP.** Adding a language means one more `CommentSyntax`; tree-sitter is the likely route for JS/Go.
- **The shipped judge reads the comment, not the code** (the finding from `research/data/context_pairs.json`). It removes comments that are *worded* like restatements, and won't catch one that's only redundant given the code next to it. This is why the commit is easy to review and revert.
- **Docstrings aren't judged yet**, only `#` comments.
- **It's synchronous:** about 2 s to load the model plus about 25 ms per comment on each commit.

## Open questions

1. Is the two-commit reading above right? It drives the hook choice.
2. Is Python-only acceptable for the MVP?
3. Should it judge only comments added in the commit (my proposal) or every comment in the touched files?
4. Are you happy with `papers-please` as the name of both the package and the CLI?
