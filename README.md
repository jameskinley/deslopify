# deslopify

A git `post-commit` hook that removes newly added comments which don't add anything to the code.

Your commit goes in untouched. deslopify then judges each comment the commit *added*, in Python and Java files, with an on-device model. It removes the ones that just restate the code or narrate an edit, in a follow-up commit that says why:

```
Remove 4 comments that don't add to the code

deslopify judged these comments, added in ede9da1, as not useful:

  src/Invoice.java:10  0.46  Getter for the number
  src/Invoice.java:12  0.39  return the number
  src/billing.py:7     0.41  Loop over the attempts
  src/billing.py:8     0.32  call the gateway

Kept 3 comments. Threshold 0.50, model typed-decisions.
Run `git revert <this commit>` to restore them.

Deslopify: ede9da1
```

History is never rewritten: nothing is amended or rebased, and `git revert` brings the comments back.

## Install

**You need** Python 3.10 or newer, git, and about 3 GB of disk space for PyTorch and the model. It runs on the CPU, and uses the Apple GPU (MPS) or CUDA when there is one. The repo isn't published yet, so you install from a local clone. The examples assume it's at `~/Repos/deslopify`.

**1. Install the tool (once per machine).** With [pipx](https://pipx.pypa.io), which keeps it in its own environment:

```sh
brew install pipx && pipx ensurepath   # if you don't have pipx yet; open a new terminal afterwards
pipx install ~/Repos/deslopify
```

Or without pipx, in a plain virtual environment:

```sh
python3 -m venv ~/.deslopify
~/.deslopify/bin/pip install ~/Repos/deslopify
ln -s ~/.deslopify/bin/deslopify ~/.local/bin/deslopify   # or anywhere on your PATH
```

**2. Turn it on in each repository** you want cleaned:

```sh
cd your-repo
deslopify install
```

This writes `.git/hooks/post-commit`, or the equivalent under `core.hooksPath`. The first time, it downloads the model from Hugging Face (about 1.7 GB, cached in `~/.cache/huggingface`). It won't overwrite a `post-commit` hook it didn't write. If you already have one, it prints the line to add to yours instead.

**3. Check it works.** Make a commit that adds a comment like `# increment i` above `i += 1`, then run `git log`. You'll see a `Remove 1 comment…` commit after yours.

**Updating:** run `pipx install --force ~/Repos/deslopify`, or `~/.deslopify/bin/pip install --force-reinstall --no-deps ~/Repos/deslopify`. Hooks keep working because the tool's Python stays in the same place. If you reinstall it somewhere else, run `deslopify install` again in each repo.

**Uninstalling:** run `deslopify uninstall` in each repo, then `pipx uninstall deslopify`, or delete `~/.deslopify`.

## Use

Commit as normal. You can also:

- **Preview** with `deslopify check`, which shows what would be removed from the last commit, with scores, and changes nothing.
- **Skip once** with `DESLOPIFY_SKIP=1 git commit …`.
- **Tune** with `git config deslopify.threshold 0.6`. A comment is kept when its usefulness is above the threshold; the default is 0.5.
- **Undo** with `git revert <cleanup commit>`. Revert commits are never cleaned up.

## What it does and doesn't touch

- **Judged:**
  - Only comments whose lines were all added in the commit. Existing comments are never touched.
  - Consecutive line comments are judged as one block, and trailing comments on their own.
  - Java `/* … */` comments are judged too.
- **Never judged:**
  - Documentation comments (Python docstrings, Javadoc).
  - Tool directives:
    - Python: shebang, encoding, `noqa`, `type:`, `pragma`, `fmt:`, `pylint:`, `mypy:`, `isort:`, `region`
    - Java: `noinspection`, `NOSONAR`, `CHECKSTYLE`, `@formatter:`, `$NON-NLS`, `language=`, `region`
- **Skipped:**
  - Files with uncommitted changes, and files that would no longer parse.
  - Merge commits, including a conflicted merge you finish with `git commit`, and squash merges.
  - Revert commits and deslopify's own commits.
  - Anything while a rebase, merge, cherry-pick or revert is in progress.
- **The cleanup commit** contains only the edited files, so anything else you have staged stays staged.
- **It never fails your commit:** errors become a one-line warning.

## How it decides

Each comment goes to [Laya](https://huggingface.co/convaiinnovations/laya)'s `typed-decisions` checkpoint as a two-option choice: does it tell the reader something the code doesn't already say? That takes about 25 ms per comment on an Apple GPU, plus about 2 s to load the model per commit.

The prompt was tuned in `research/`. It scores 90/100 on the labelled set in `research/data/comments.json`, with thresholds fitted on the dev half and 46/50 on the held-out half. It scores 18/20 on the unseen Java set.

Each run appends latency, memory and counts to `.git/deslopify/telemetry.jsonl`.

## Limitations

- **It reads the comment, not the code.** The winning prompt judges how a comment is *worded*. A comment that is only redundant because of the code next to it, like `// timeout in seconds` above `TIMEOUT_SECONDS = 30`, won't be caught (see `research/data/context_pairs.json`). No Laya prompt tried did better without fine-tuning.
- **Python and Java only.** Another language means one `LanguageSpec` in `src/deslopify/syntax.py` plus its tree-sitter grammar.
- **It runs synchronously** in the hook.

## Develop

```sh
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest                 # fast tests: syntax, cleanup, hook (end-to-end through real git commits)
.venv/bin/pytest -m model        # accuracy gates with the real model: ≥90/100 and ≥18/20 on Java
.venv/bin/python -m research.experiment "typed-decisions/*/json/none"   # compare prompts; logs to research/telemetry/
```

The layout is ports and adapters:

| Module | Role |
|---|---|
| `domain.py` | the types and the `CommentSyntax`, `CommentJudge` and `Repository` ports |
| `cleanup.py` | the use case |
| `syntax.py` | tree-sitter adapter |
| `laya_judge.py` | the model adapter and the tuned prompt |
| `git_repo.py` | the only code that runs git |
| `hook.py`, `cli.py` | installing the hook and the command line |

`DESLOPIFY_JUDGE=module:Class` swaps in any other `CommentJudge`.
