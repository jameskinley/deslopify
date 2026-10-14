# deslopify

After each commit, deslopify removes the comments that commit added which don't add to the code. It judges them on-device with [Laya](https://huggingface.co/convaiinnovations/laya) and makes a follow-up commit that says why. `git revert` brings them back.

## Install

```sh
uv tool install --managed-python --reinstall .    # once per machine, from this checkout: installs the `deslopify` command; re-run to update
cd your-repo
deslopify install      # once per repo: adds the post-commit hook, downloads the model (~1.7 GB, first time only)
```

## Commands

Run these inside a repository:

| Command | What it does |
|---|---|
| `deslopify install` | Writes `.git/hooks/post-commit`, respecting `core.hooksPath`, and downloads the model. It won't replace a hook it didn't write; if you have one, it prints the line to add to yours. |
| `deslopify uninstall` | Removes the hook, if deslopify wrote it. |
| `deslopify check [<commit> \| --staging]` | Shows a table of every comment added, with its score, the decision (keep, remove or skip) and the threshold in use. With no argument it checks the last commit, exactly as the hook would; give it a commit to check that one, or `--staging` to check what's staged. It changes nothing. |
| `deslopify replay <commit> [--check]` | Re-judges every comment added from `<commit>` to HEAD at the current threshold (for example after raising it) and removes the useless ones in one new commit. History isn't rewritten, and comments from before `<commit>` are left alone. `--check` shows the table and changes nothing. |
| `deslopify run` | Cleans up the last commit now. This is what the hook runs; use it by hand if you skipped the hook. |
| `deslopify update` | Updates to the newest `vX.Y.Z` release tag on the remote (`Source` in `pyproject.toml`). `--check` only reports whether one is available. |
| `deslopify --version` | Prints the installed version, to confirm an update was picked up. |

## How it works

```mermaid
flowchart LR
    A[git commit] --> B[post-commit hook]
    B --> C{merge, revert, rebase<br/>or deslopify commit?}
    C -- yes --> Z[do nothing]
    C -- no --> D[comments added<br/>in this commit]
    D --> E[Laya scores each one<br/>0 useless … 1 useful]
    E --> F{score above<br/>threshold?}
    F -- yes --> G[keep]
    F -- no --> H[remove]
    H --> I[follow-up commit listing<br/>each removal and its score]
```

It only touches comments added in the commit, and it judges how a comment is worded, not the code around it.

## Configuration

Settings are git config, per repo or with `--global`:

| Setting | Default | Effect |
|---|---|---|
| `deslopify.threshold` | `0.5` | How strict it is. A comment is kept if its score is above this, so higher removes more. |
| `deslopify.languages` | `python,java` | Which languages to clean. Supported: `python` (`.py`) and `java` (`.java`). |
| `deslopify.subject` | `Remove N comments that don't add to the code` | The cleanup commit's subject line. `{count}` is replaced by the number removed. |

```sh
git config deslopify.threshold 0.6
git config --global deslopify.subject "chore: remove {count} redundant comments"
```

The commit body always lists each removed comment's location, score and text, and ends with a `Deslopify: <sha>` trailer. To skip once, run `DESLOPIFY_SKIP=1 git commit …`.

Every run is logged to `.git/deslopify/deslopify.log`: what it judged, removed and skipped, and why, how long it took, and a full traceback if it fails, including native crashes.

## Development

```sh
uv sync              # creates .venv with the dev dependencies
uv run pytest        # add `-m model` for the slow tests that load the Laya checkpoint
```
