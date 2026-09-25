# Laya comment-usefulness POC: assertions + question tuning — Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Get the POC running, give it a labelled set of assertions that reflect *your* definition of a useful comment, and pick the question wording that scores best on the base `laya` checkpoint, so there is a known baseline before fine-tuning.

**Architecture:** No structural change. `app.py` gains a table of labelled cases. `laya_provider.py` gets its question rewritten and a crash fixed. `decision_box.py` stays as it is: the provider keeps returning `action == "true"/"false"`.

**Tech Stack:** Python 3.14 venv, `laya` 0.3.20 (`Router`, English checkpoint `convaiinnovations/laya`, ModernBERT-large, 512-token context), pydantic.

**Sources used:** the installed `laya` package source and README (`.venv/.../laya-0.3.20.dist-info/METADATA`), and the HF model card. The task memory file (`AW_TASK_MEMORY`) is empty, so it gave no input.

---

## What I found before planning

1. **It will crash on first run.** `LayaProvider.provide` loops `for answer in raw_outcome["answers"]`, but `answers` is a dict keyed by question id (`agent.py:678-705`). Each `answer` is the string `"allow_comment"`, so `answer["answers"]` raises `TypeError: string indices must be integers`.
2. **How to run it.** `app.py` uses relative imports (`from .laya_provider ...`) and `src/` has no `__init__.py`, so `python src/app.py` fails with an ImportError. Run it from the repo root with `.venv/bin/python -m src.app`. The first run downloads the English checkpoint from Hugging Face; nothing is cached yet.
3. **The current question uses the labels the README says to avoid.** From the README's "Honest limits": *"Avoid boolean-word labels in `choice` questions. Choice keys are rendered verbatim, and the current checkpoints can follow labels such as `true`/`false` or `yes`/`no` instead of the option descriptions. Use semantic labels or opaque labels such as `A`/`B`."*
4. **The two criteria are almost the same text.** Each option is rendered as `key: description` next to a `[MASK]` token and scored on its own (`common.py:49-68`). "provides useful information that cannot be inferred" and "does not provide useful information that cannot be inferred" differ by one word, which leaves the model little to tell them apart.
5. **Don't expect much zero-shot.** The README says the base checkpoints are *"near chance on typed-decisions zero-shot"* (0.362 against a 0.318 random baseline) and *"Laya is a fast base to specialise, not a zero-shot decision engine."* Some assertions will probably fail before fine-tuning. So a bare `assert` that stops at the first failure gives almost no signal.
6. **`noul` is the natural type for a yes/no question**, and it is the strongest primitive on the fine-tuned checkpoint (0.857). But on the English checkpoint it *"can follow its option labels instead of the state"*. The README's workaround is `labels: {"true": "A", "false": "B"}`. It's worth comparing, not assuming.

## Open questions for you (these block Task 2)

**Q1: What counts as a useful comment?** Your instruction was not to assume, so here is what I can find in writing:
- The current question: *"useful information that can't be inferred from the code itself"*.
- Assertion 1: a comment that restates what the code does → **not useful**.
- Your global CLAUDE.md: comments *"explaining what you did, and why ... are strongly discouraged unless ... essential to understand what was done"*. That suggests comments narrating a change are **not useful**, and comments needed to understand the code **are**.
- **Assertion 2 conflicts with that.** `"This is used to print a string out"` on `def printer(string): print(string)` is expected to be `True`, yet it restates the code the same way assertion 1 does. Is it intended (for example, "used to" describes purpose), or should it be `False`?

**Q2: Label the candidate cases below.** Each has a proposed label and the rule it comes from. Correct any you disagree with, and decide the ones marked `?`.

| # | Comment | Code | Proposed | Basis |
|---|---|---|---|---|
| 1 | This code is a function that adds two numbers. | `def add(a, b): return a + b` | False | existing assertion |
| 2 | This is used to print a string out | `def printer(string): print(string)` | ? (currently True) | existing assertion, see Q1 |
| 3 | Increment i by one | `i += 1` | False | restates code |
| 4 | Loop over every user and email them | `for user in users: send_email(user)` | False | restates code |
| 5 | Changed this to use a set instead of a list | `seen = set()` | False | narrates a change (CLAUDE.md) |
| 6 | Returns the user's name | `def get_name(user): return user.name` | False | restates code |
| 7 | Retry up to 3 times because the payment gateway returns 503s during deploys | `for attempt in range(3):\n    if charge(card): break` | True | why + outside context |
| 8 | Keep this sorted: find_slot does a binary search over it | `slots.append(slot)\nslots.sort()` | True | constraint that lives elsewhere |
| 9 | The API sends timestamps in milliseconds, not seconds | `created = datetime.fromtimestamp(raw / 1000, tz=timezone.utc)` | True | outside fact |
| 10 | O(n^2), but n is at most 10 (one per region) so it's fine | `for a in regions:\n    for b in regions:\n        link(a, b)` | True | design rationale |
| 11 | Returns the total in pounds | `def total_pence(items): return sum(i.price_pence for i in items)` | ? | misleading comment: not useful, or out of scope? |
| 12 | Converts a Celsius temperature to Fahrenheit | `def c_to_f(c): return c * 9 / 5 + 32` | ? | describes purpose the formula already shows |

**Q3: Assertion style.** With a near-chance base model, do you want (a) one `assert` per case, as now (stops at the first failure), or (b) a case table with a single assert that lists every failing case (my recommendation, sketched in Task 2)?

---

## File structure

- Modify: `src/laya_provider.py`: fix the crash (Task 1), then swap in the winning question (Task 4)
- Modify: `src/app.py`: labelled case table plus assertion (Task 2)
- Scratch only (not in the repo): `<scratchpad>/compare_questions.py`, a throwaway script that scores question variants (Task 3)
- Untouched: `src/decision_box.py`

---

### Task 1: Make it run

**Files:** Modify `src/laya_provider.py:22-29`

- [ ] **Step 1: Run as-is to confirm the crash**

Run: `cd /Users/james.kinley/Repos/papers-please && .venv/bin/python -m src.app`
Expected: the checkpoint downloads, then `TypeError: string indices must be integers` in `provide`.

- [ ] **Step 2: Fix `provide`**

```python
    def provide(self, state: str) -> list[LayaOutcome]:
        answers = self._router.predict(state, self._questions)["answers"]

        return [LayaOutcome(action=answers["allow_comment"]["choice"])]
```

- [ ] **Step 3: Re-run and record the baseline**

Run: `.venv/bin/python -m src.app`
Expected: runs to completion or fails an assertion (both are fine here). Also note which checkpoint the router picked (`result["routing"]["model"]`). If it isn't `english`, add `model="english"` to the `predict` call so every run uses the same checkpoint.

### Task 2: Labelled assertions in `app.py` (after Q1–Q3 are answered)

**Files:** Modify `src/app.py`

- [ ] **Step 1: Replace the two asserts with the confirmed case table** (option (b) shown; for option (a), use one `assert` per row)

```python
# POC for Jev / Laya type models.
from .laya_provider import LayaProvider
from .decision_box import DecisionBox

box = DecisionBox(decisionProvider=LayaProvider())

CASES = [
    ("This code is a function that adds two numbers.", "def add(a, b): return a + b", False),
    # ...remaining rows from the confirmed Q2 table
]

failures = [
    (comment, expected)
    for comment, code, expected in CASES
    if box.isThisCommentUseful(comment, code) != expected
]

assert not failures, f"{len(failures)}/{len(CASES)} wrong: {failures}"
```

- [ ] **Step 2: Run against the *current* question to get the baseline score**

Run: `.venv/bin/python -m src.app`
Expected: probably an AssertionError listing the wrong cases. Note the count; it's the number to beat.

### Task 3: Compare question variants (scratch script, no app changes)

With only about 12 cases, pass/fail alone is too coarse to choose between wordings. The script also reports the mean probability given to the correct label, which works as a tie-breaker.

- [ ] **Step 1: Write `<scratchpad>/compare_questions.py`** using a copy of the confirmed `CASES` and these variants:

```python
from laya import Router

CASES = [...]  # copy of the confirmed table from app.py

INFORMATIVE = "explains why, a constraint, a side effect or outside context that the code itself does not show"
REDUNDANT = "restates what the code already says, or describes a change that was made"
INSTRUCTIONS = "Does this comment tell the reader something the code does not already say?"

VARIANTS = {
    "v0_current": ({
        "type": "choice",
        "instructions": "Does this code comment provide useful information that can't be inferred from the code itself?",
        "criteria": {
            "true": "The comment provides useful information that cannot be inferred from the code.",
            "false": "The comment does not provide useful information that cannot be inferred from the code.",
        },
    }, "true"),
    "v1_semantic_keys": ({
        "type": "choice", "instructions": INSTRUCTIONS,
        "criteria": {"informative": INFORMATIVE, "redundant": REDUNDANT},
    }, "informative"),
    "v2_opaque_keys": ({
        "type": "choice", "instructions": INSTRUCTIONS,
        "criteria": {"A": INFORMATIVE, "B": REDUNDANT},
    }, "A"),
    "v3_noul_ab": ({
        "type": "noul", "instructions": INSTRUCTIONS,
        "criteria": {"true": INFORMATIVE, "false": REDUNDANT},
        "labels": {"true": "A", "false": "B"},
    }, None),
}

router = Router()

for name, (question, useful_key) in VARIANTS.items():
    correct, p_expected = 0, []
    for comment, code, expected in CASES:
        answer = router.predict(f"Comment: {comment}\nContext: {code}", {"q": question}, model="english")["answers"]["q"]
        p_useful = answer["noul"] if useful_key is None else answer["probabilities"][useful_key]
        correct += (p_useful > 0.5) == expected
        p_expected.append(p_useful if expected else 1 - p_useful)
    print(f"{name}: {correct}/{len(CASES)} correct, mean P(expected)={sum(p_expected) / len(p_expected):.3f}")
```

The state string matches what `DecisionBox` sends today, so these scores carry over to the app.

- [ ] **Step 2: Run it and paste the four result lines back to you**

Run: `.venv/bin/python <scratchpad>/compare_questions.py` (from the repo root)

- [ ] **Step 3: Agree on a winner with you.** If the scores are close, I'll add one or two wording tweaks of the leading variant, but no more. Tuning the wording against 12 cases soon becomes fitting to the test set, which fine-tuning is meant to fix properly.

### Task 4: Put the winner into `laya_provider.py`

**Files:** Modify `src/laya_provider.py`

- [ ] **Step 1: Replace `self._questions` with the winning variant.** If it doesn't use `true`/`false` keys (v1/v2), map its answer back so `DecisionBox` is unchanged, e.g. for v1:

```python
        return [LayaOutcome(action="true" if answers["allow_comment"]["choice"] == "informative" else "false")]
```

For v3 (`noul`): `action="true" if answers["allow_comment"]["noul"] > 0.5 else "false"`.

- [ ] **Step 2: Run the app and confirm its failure count matches the script's result for that variant**

Run: `.venv/bin/python -m src.app`

---

## Out of scope (flagged, not doing)

- Passing a dict state (`{"comment": ..., "code": ...}`, which Laya serialises to JSON) instead of the `Comment:/Context:` string. It might help, but it's a `DecisionBox` change.
- Fine-tuning. The notebook is `notebooks/laya_finetune_typed_decisions_2xT4_kaggle.ipynb` in the laya GitHub repo. I haven't read its dataset format yet, so I can't say how directly `CASES` will feed into it.
- Temperature calibration: this only matters once you start gating on `confidence`.

---

## Results (2026-09-24)

Scope change from you: return a confidence value rather than a choice, so the user can be shown why a comment was removed. `LayaOutcome.usefulness` is now P(informative), and `DecisionBox.howUsefulIsThisComment` replaces `isThisCommentUseful`.

Scored on rows 1–10 (my proposed labels; row 2 kept as your `True`; rows 11–12 left out until you decide them), pinned to the `english` checkpoint:

| variant | correct | mean P(expected) |
|---|---|---|
| v0_current | 2/10 | 0.299 |
| v1_semantic_keys | 4/10 | 0.484 |
| **v2_opaque_keys (adopted)** | **9/10** | **0.580** |
| v3_noul_ab | 6/10 | 0.512 |
| v2, A/B descriptions swapped | 7/10 | 0.521 |
| v2, option order swapped | 7/10 | 0.520 |

- The two swapped rows show that part of v2's 9/10 is bias towards `A` or towards the first option.
- Every v2 probability sits between 0.29 and 0.69. The ordering is mostly right, but these values are weak as an explanation shown to a user.
- The only case the app still fails is row 5, "Changed this to use a set…", at 0.59.

### Prompt tuning round 2

"Separation" is mean P(useful) on the useful cases minus mean P(useful) on the redundant cases. Unlike the 0.5 cut-off, it isn't affected by bias.

| variant | correct @0.5 | separation |
|---|---|---|
| **v2 (kept)** | **9/10** | **+0.160** |
| v4: v2 asked both ways round, averaged | 9/10 | +0.101 |
| v5: instructions name "Comment"/"Context" | 6/10 | +0.111 |
| v6: 3-way (keep / restates / narrates change) | 6/10 | +0.139 |
| v6 with option order reversed | 6/10 | +0.071 |
| v7: 3-way, concrete "narrates" wording | 7/10 | +0.162 |
| v2 with a dict state `{"comment", "code"}` | 5/10 | +0.037 |

- Averaging both A/B arrangements cancels the bias but also reduces separation, so it isn't worth doing.
- The 3-way variants would give a removal reason, but the reasons aren't reliable. v6 correctly names "narrates a change" (0.90) on row 5, then also gives it for "Increment i by one" (0.67).
- 0.5 is too high a cut-off for three options, so compare those rows on separation rather than accuracy. On that measure v7 matches v2 but no more.
- Each tweak moves the result by about one case out of 10, which is within noise. The next useful step needs more labelled cases, and those depend on Q1/Q2.

### Dataset (50 cases) — `data/comments.json`

Run `python -m src.compare_questions` to score question variants, or `python -m src.app` for the assertions. The longest case still has 343 tokens to spare before truncation.

| variant | correct @0.5 | separation |
|---|---|---|
| current (v2) | 35/50 | +0.111 |
| current, A/B swapped | 31/50 | +0.053 |

- Most misses fall between 0.43 and 0.59.
- Two of the three narrates-a-change cases fail (the set/list one and the httpx one).
- Most of the longer useful cases score just under 0.5, and so do the "why" comments whose reason is an outside or ordering constraint.

---

## Round 3: 100 cases, approach grid, telemetry (branch `prompt-tuning`)

**Result: 90/100, which meets the target.** The approach is `typed-decisions/ab-i0a0b1/json/none`:
- the `typed-decisions` checkpoint
- the choice question with the original instructions and "useful" text, and the redundant text "only repeats what the code already says in words, or is a note about an edit, or says nothing"
- a JSON state that contains the comment and no code

It scores 44/50 dev and 46/50 holdout. The fitted cut-off is exactly 0.5. It takes 23.5 ms per comment on MPS, loads in about 2 s, and uses about 2 GB of GPU memory.

How to run:
- `python -m src.app` asserts at least 90/100 and prints the telemetry summary.
- `python -m src.experiment [--dataset=path] "<glob>"` scores approaches. Every run is appended to `telemetry/experiments.jsonl` with the git revision, dataset hash, per-case scores and on-device telemetry.
- `python -m src.ensembles` searches averages offline from logged scores.

Method: the 50 new cases are the holdout split. Cut-offs are fitted on the dev split only, and approaches are picked by dev accuracy. Holdout is only used as a check.

Findings, in order of impact:

| lever | effect (total /100) |
|---|---|
| checkpoint: `english` → `typed-decisions` | 70 → 79 (same prompt) |
| redundant wording (b1) + JSON state | 79 → 83 |
| context: full code → comment only | 83 → **90** |
| question type | choice ≫ score > noul on every checkpoint; `multilingual` weakest |
| averaging several approaches | up to 94, but holdout stays at 46/50, at 2–3× the latency |
| inline comment (inside the code) instead of labelled | worse almost everywhere |
| reviewer-style keys (`keep`/`remove`) | much worse (about 55): the key words pull the answer |

**Caveat: the winner never sees the code.** `data/context_pairs.json` has 10 pairs where the same comment is useful or redundant depending on the code, e.g. "Timeout in seconds" above `TIMEOUT = 30` versus above `TIMEOUT_SECONDS = 30`.
- The comment-only approach can't separate them (0/10 pairs).
- Code-aware approaches move the score the right way on 7–9 of 10 pairs, but the shift is too small to change the decision. With cut-offs from the main set, every approach gets 10–13 of 20.

In short, Laya is judging how the comment is worded, not comparing it with the code. Redundancy that depends on context needs something else, such as fine-tuning or a different model.

Of the 10 remaining misses, 3 are "your call" labels: "Round up to the next power of two", "Retries 5 times before giving up" and "Copied from the vendor SDK…". 90/100 is right at the target, so any label change moves it.
