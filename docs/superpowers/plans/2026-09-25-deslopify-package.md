# deslopify package — Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the tuned POC into an installable tool, `deslopify`. After each commit you make, it creates a second commit that removes the comments you just added in Python or Java that aren't useful, and the commit message says why each was removed.

**Architecture:** A small ports-and-adapters layout.
- The pure domain (comments, verdicts, the clean-up use case) depends only on two interfaces: something that finds and removes comments in a language, and something that judges them.
- Laya, git and tree-sitter are adapters behind those interfaces.
- The research tooling moves to `research/` and uses the same Laya adapter as the product, so the prompt is defined once.

**Tech Stack:** Python ≥3.10, `laya` 0.3.20 (`typed-decisions` checkpoint), `tree-sitter` with `tree-sitter-python` and `tree-sitter-java`, stdlib `argparse`/`subprocess`, pytest, and hatchling for the build.

---

## Decisions (confirmed 2026-09-25)

- **Two commits.** Your commit goes in untouched, then deslopify adds a follow-up commit that only deletes comments.
- **Git `post-commit` hook, not a Claude hook:**

| | git `post-commit` | Claude hook (e.g. PostToolUse on Edit/Write) |
|---|---|---|
| Two-commit flow | natural | no commit boundary to hook on |
| Covers | every author, human or AI | only code Claude writes |
| Audit trail / "show why we removed it" | commit message with a score per comment | changes happen silently mid-session |
| Undo | `git revert <sha>` | none built in |
| Rewrites history | never; it adds a commit | n/a |

- **Only comments added in the commit are judged.** Existing comments are never touched.
- **Python and Java for the MVP.**
- **Named `deslopify` everywhere:** the package, the CLI, the commit trailer, the git config section, the env var and the repo folder. You'll move the folder when the package work is done; moving it mid-way would break the `.venv`.
- **PEP 8 naming throughout.** The POC's camelCase (`howUsefulIsThisComment`) goes.

## Behaviour (MVP)

On `git commit`, the hook runs `deslopify run`:

1. **Guards: exit quietly if any of these hold.**
   - `DESLOPIFY_SKIP=1` is set.
   - HEAD is a deslopify commit (it has the `Deslopify:` trailer). This stops it triggering itself.
   - HEAD is a merge commit.
   - A rebase, merge, cherry-pick or revert is in progress.
2. **Find the comments to judge.** For each `.py` or `.java` file changed in HEAD, find the comments whose lines were all *added* in that commit.
   - Consecutive full-line comments at the same indentation count as one block. Trailing comments count on their own.
   - Documentation comments aren't judged: Python docstrings are strings, not comments, and Java `/** … */` Javadoc is skipped.
   - Tool directives are never judged:
     - Python: shebang, encoding, `noqa`, `type:`, `pragma`, `fmt:`, `pylint:`, `mypy:`
     - Java: `noinspection`, `NOSONAR`, `CHECKSTYLE`, `@formatter:`, `$NON-NLS`, `language=`
3. **Judge each comment** with the tuned Laya prompt and keep it if its usefulness is above the threshold (default 0.5).
4. **Remove the rest**, but only in files with no uncommitted changes; other files are skipped with a warning.
   - A full-line comment or block is deleted with its lines.
   - A trailing comment is cut off, along with the whitespace before it.
   - Before writing, it re-parses the cleaned file with tree-sitter and skips the file if the parse now has errors that the original didn't.
5. **Commit the edited files only** (`git commit -- <paths>`), so anything else you have staged stays staged:

   ```
   Remove 2 comments that don't add to the code

   deslopify judged these comments, added in 1a2b3c4, as not useful:

     src/billing.py:14            0.21  Increment the retry counter
     src/main/java/Invoice.java:31  0.34  Getter for the invoice number

   Kept 3 comments. Threshold 0.50, model typed-decisions.
   Run `git revert <this commit>` to restore them.

   Deslopify: 1a2b3c4
   ```
6. **Never fail your commit.** Any error prints a one-line warning and exits 0, because your commit has already been made.

The CLI is `deslopify`:
- `install` / `uninstall` writes or removes `post-commit`. It respects `core.hooksPath`, refuses to overwrite a hook it didn't write, pins the absolute path of the executable, and pre-downloads the model (about 1.7 GB) so the first commit isn't slow.
- `check [paths…]` is a dry run: it prints each comment with its score and a keep/remove decision, and changes nothing. You'd use it to build trust or to tune the threshold.
- `run` is the hook entry point.

Config comes from git and the environment, so there's no new file format: `git config deslopify.threshold 0.6`, and `DESLOPIFY_SKIP=1 git commit …` for a one-off skip.

Telemetry: each run appends one line to `$GIT_DIR/deslopify/telemetry.jsonl`. It holds the comments judged and removed, p50/p95 ms, load ms, device, model and version. It stays local and is never committed.

## Architecture

```
pyproject.toml                   # package metadata, `deslopify` console script, pytest config
src/deslopify/
  domain.py      # Comment, Verdict, CleanupReport (frozen dataclasses)
                 # CommentJudge and CommentSyntax protocols (the two ports)
  cleanup.py     # Cleanup use case: find → judge → remove → commit; also builds the commit message
  syntax.py      # TreeSitterSyntax, a single CommentSyntax adapter configured per language:
                 #   PYTHON = LanguageSpec(".py", "#", node types, directives)
                 #   JAVA   = LanguageSpec(".java", "//", node types, directives, skip "/**")
                 # extraction, block grouping, removal and the re-parse check live here once
  laya_judge.py  # LayaPrompt (question + state builder + model), DEFAULT_PROMPT (the tuned one), LayaJudge
  telemetry.py   # the Laya hook from the POC, plus a per-run summary writer
  git_repo.py    # GitRepository: the only module that runs git
  hook.py        # install/uninstall: hook path resolution, marker, script template
  cli.py         # argparse wiring; builds the real adapters and hands them to Cleanup
research/
  approaches.py  experiment.py  ensembles.py   # grid + runner, rebuilt on LayaPrompt/LayaJudge
  data/comments.json  data/context_pairs.json  data/java.json (new)
  telemetry/experiments.jsonl
tests/
  test_syntax.py    # the same behaviour table run for both languages (parametrised), plus language-specific cases
  test_cleanup.py   # use case against a fake judge and a temporary git repo
  test_hook.py      # install/uninstall, hooksPath, refusing foreign hooks, recursion guard
  test_accuracy.py  # @pytest.mark.model: DEFAULT_PROMPT ≥90/100 on comments.json and ≥18/20 on java.json
```

The dependencies only point inwards: `cli` → `cleanup` → `domain` ← adapters. The use case never imports laya or tree-sitter and never runs git; it gets them through its constructor. That lets `test_cleanup.py` use a fake judge and a real temporary repo.

Adding a third language means adding a `LanguageSpec` and a grammar package. There's no new class, which is the DRY payoff of tree-sitter over a hand-written Java lexer (checked: tree-sitter 0.26 on Python 3.14 correctly ignores `//` inside Java strings and text blocks, and `#` inside Python strings and f-strings).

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
    language: str        # "python" | "java"
    text: str            # markers stripped; a block's lines joined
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
    def supports(self, path: str) -> bool: ...
    def comments(self, path: str, source: str) -> list[Comment]: ...
    def without(self, source: str, comments: list[Comment]) -> str: ...

class CommentJudge(Protocol):
    def usefulness(self, comment: Comment, source: str) -> float: ...
```

`LayaPrompt.state` takes a `Comment` and the file's source. The shipped prompt uses the comment-only JSON state that scored 90/100; `language` is already a field in that state. The research grid expresses its formats and context windows as other `state` functions over the same types, so there's one prompt definition and no second code path.

## Tasks

Each task ends with its tests passing and one commit. The work starts from `main` after merging `prompt-tuning` in (a merge, not a rebase).

### Task 0: Merge `prompt-tuning` into `main`
- [x] `git switch main && git merge --no-ff prompt-tuning`, then branch `package` for this work.

### Task 1: Package skeleton and moving the research code
- [x] Add `pyproject.toml`: hatchling, `requires-python >=3.10`.
  - Dependencies: `laya==0.3.20`, `tree-sitter`, `tree-sitter-python`, `tree-sitter-java`.
  - A dev extra with `pytest`.
  - The `deslopify = deslopify.cli:main` script and the pytest `model` marker.
- [x] Move `data/`, `telemetry/experiments.jsonl` and `experiment.py`, `ensembles.py`, `approaches.py`, `cases.py` into `research/`, and delete `app.py`, `decision_box.py` and `laya_provider.py`.
- [x] `pip install -e ".[dev]"`, then check that `python -m research.experiment "typed-decisions/ab-i0a0b1/json/none"` still prints 90/100.
- [x] Commit: "Restructure as the deslopify package; move experiments to research/".

### Task 2: Domain and syntax adapter (Python and Java)
- [x] Write `test_syntax.py` first, parametrised over both languages. It covers:
  - a full-line comment above code, which gets `target_line` = the next code line
  - consecutive line comments merged into one block
  - a trailing comment
  - a comment marker inside a string (and Java text blocks, and Python f-strings) not counting as a comment
  - directives being skipped
  - Javadoc being skipped
  - `/* … */` block comments being judged as one comment
  - full-line removal deleting the lines
  - trailing removal keeping the code and stripping trailing spaces
  - the cleaned output re-parsing with no new errors
- [x] Implement `domain.py` and `syntax.py` to pass them.
- [x] Commit.

### Task 3: Laya judge, telemetry, and a Java check of the prompt
- [x] Move the tuned question and comment-only state into `laya_judge.py` as `DEFAULT_PROMPT`, and add `LayaJudge`. `telemetry.py` gains the per-run summary.
- [x] Rebuild `research/approaches.py` on `LayaPrompt`.
- [x] Add `research/data/java.json`: 20 Java cases, 10 useful and 10 not, in the same format with `your call` notes. They include Java-typical slop such as "Getter for name", "Default constructor", and `// TODO Auto-generated method stub`.
- [x] Write `test_accuracy.py` (marked `model`) asserting ≥90/100 on `comments.json` and ≥18/20 on `java.json` at the 0.5 threshold.
- [x] If Java falls short, tune the wording with `research.experiment` on the Java set, re-checking that the main set stays ≥90. The Java set is new, so there's no held-out Java split; I'll report that honestly.
- [x] `pytest -m model` passes. Commit.

### Task 4: Git adapter and the clean-up use case
- [x] Write `test_cleanup.py` against temporary repos and a fake judge that scores by keyword. It covers:
  - only added comments are judged, in both languages
  - a file with uncommitted changes is skipped, and other staged work stays staged
  - the cleanup commit contains only comment deletions
  - the message lists path:line, score and text, and has the trailer
  - no commit is made when nothing is removed
  - the initial commit (no parent) works
  - merge commits and in-progress rebases are skipped
  - a deslopify commit at HEAD is skipped
- [x] Implement `git_repo.py` (it gets added line ranges from `git diff --unified=0 <parent> <sha>`) and `cleanup.py`.
- [x] Commit.

### Task 5: CLI and hook installer
- [x] Write `test_hook.py`: installing into a temporary repo writes an executable `post-commit` with the marker and an absolute path; `core.hooksPath` is respected; a foreign hook is refused; uninstall only removes our own hook.
- [x] Add an end-to-end test: install, commit one `.py` and one `.java` file, each with one redundant and one useful comment, and assert the two commits. It uses the fake judge through a test-only environment switch; I'll also check it once by hand with the real model.
- [x] Implement `hook.py` and `cli.py` (`install`, `uninstall`, `check`, `run`). Commit.

### Task 6: README
- [x] Cover install (`pipx install git+…` then `deslopify install`), what happens on commit, `check`, config, how to undo, and the limitations below. Commit.

## Limitations to state plainly in the README

- **Python and Java only.** Each new language is a `LanguageSpec` plus its tree-sitter grammar.
- **The shipped judge reads the comment, not the code** (the finding from `research/data/context_pairs.json`). It removes comments that are *worded* like restatements, and won't catch one that's only redundant given the code next to it. This is why the commit is easy to review and revert.
- **Documentation comments aren't judged** (Python docstrings, Javadoc).
- **It's synchronous:** about 2 s to load the model plus about 25 ms per comment on each commit.

## Not doing now

- No Claude hook, no pre-commit-framework manifest, no background mode, no config file.

---

## Outcome (2026-09-25, branch `package`)

All tasks are done:
- 30 fast tests pass (`pytest`), and the model gates pass (`pytest -m model`: 90/100, and 18/20 on Java with no Java tuning).
- A manual run in a scratch repo with the real model removed "Getter for the number", "return the number", "Loop over the attempts" and "call the gateway". It kept the three comments that explain why, skipped the Javadoc, and a `git revert` of the cleanup restored the comments.

Where I deviated from the plan:
- **A third port, `Repository`,** sits in `domain.py`, so the use case depends only on abstractions. `GitRepository` implements it.
- **`check` is a dry run of the last commit,** not of arbitrary paths. That matches the rule of only judging added comments, and it reuses the same code path.
- **Revert commits are skipped.** Without this, reverting a cleanup re-added the comments and the hook deleted them again. There's a regression test.
- **`DESLOPIFY_JUDGE=module:Class`** swaps the judge; the end-to-end tests use it to avoid the 1.7 GB model.
- **The nested commit** runs with `--no-verify` and with `GIT_INDEX_FILE` stripped from the environment. It's tested for both `git commit -- paths` and `git commit -a`.
- **The hook path is quiet:** Hugging Face progress bars are off, and Laya's warning about 11+ option temperatures is filtered, because the question has two options.
