# Scores Laya approaches against research/data/comments.json and appends each run to research/telemetry/experiments.jsonl.
# Run with: python -m research.experiment [--dataset=path] [pattern ...]
# Patterns are fnmatch globs over approach names (model/question/format/window), e.g. "english/*/labelled/full".
# Thresholds are fitted on the dev split only, so the holdout split stays an honest check.
import fnmatch
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from laya import Router

from .approaches import APPROACHES, CURRENT
from .cases import DATASET, Case, load_cases
from deslopify.telemetry import Telemetry

from .provider import LayaProvider

EXPERIMENTS_LOG = Path(__file__).parent / "telemetry" / "experiments.jsonl"

def correct(scored: list[tuple[Case, float]], threshold: float) -> int:
    return sum((p > threshold) == case.useful for case, p in scored)

def fit_threshold(scored: list[tuple[Case, float]]) -> float:
    ps = sorted({p for _, p in scored})
    candidates = [0.5] + [(a + b) / 2 for a, b in zip(ps, ps[1:])]
    return max(candidates, key=lambda t: (correct(scored, t), -abs(t - 0.5)))

def separation(scored: list[tuple[Case, float]]) -> float:
    useful = [p for case, p in scored if case.useful]
    redundant = [p for case, p in scored if not case.useful]
    if not useful or not redundant:
        return 0.0
    return sum(useful) / len(useful) - sum(redundant) / len(redundant)

def dataset_hash(path=DATASET) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:12]

def git_revision() -> str:
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "research"], capture_output=True, text=True).stdout.strip()
    return sha + ("-dirty" if dirty else "")

def run(approach, router: Router, telemetry: Telemetry, cases: list[Case], dataset: Path) -> dict:
    provider = LayaProvider(approach, router, telemetry)
    first_call = len(telemetry.calls)
    scored = []
    for case in cases:
        outcome = provider.provide(case.comment, "\n".join(case.code), case.target, case.language)[0]
        scored.append((case, outcome.usefulness))
    dev = [s for s in scored if s[0].split == "dev"]
    holdout = [s for s in scored if s[0].split == "holdout"]
    threshold = fit_threshold(dev)
    calls = telemetry.calls[first_call:]
    return {
        "approach": approach.name,
        "total_at_fit": correct(scored, threshold),
        "dev_at_fit": correct(dev, threshold),
        "holdout_at_fit": correct(holdout, threshold),
        "threshold": round(threshold, 4),
        "total_at_half": correct(scored, 0.5),
        "dev_separation": round(separation(dev), 4),
        "holdout_separation": round(separation(holdout), 4),
        "cases": {"total": len(scored), "dev": len(dev), "holdout": len(holdout)},
        "ms_per_comment": round(sum(c["elapsed_ms"] for c in calls) / len(cases), 1),
        "telemetry": telemetry.summary(calls),
        "dataset": dataset_hash(dataset),
        "scores": [round(p, 4) for _, p in scored],
        "misses": [f"{p:.3f} useful={case.useful} [{case.split}] {case.comment}"
                   for case, p in scored if (p > threshold) != case.useful],
    }

def main(args: list[str]) -> None:
    dataset = next((Path(a.split("=", 1)[1]) for a in args if a.startswith("--dataset=")), DATASET)
    patterns = [a for a in args if not a.startswith("--")]
    names = [n for n in APPROACHES if any(fnmatch.fnmatch(n, p) for p in patterns)] if patterns else [CURRENT.name]
    if not names:
        sys.exit(f"no approaches match {patterns}")
    telemetry = Telemetry()
    router = Router(hooks=[telemetry])
    cases = load_cases(dataset)
    revision = git_revision()
    results = []
    for name in names:
        result = run(APPROACHES[name], router, telemetry, cases, dataset)
        results.append(result)
        EXPERIMENTS_LOG.parent.mkdir(exist_ok=True)
        with open(EXPERIMENTS_LOG, "a") as f:
            f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "revision": revision, **result}) + "\n")
        print(f"{name:55} total={result['total_at_fit']:3}/{result['cases']['total']} dev={result['dev_at_fit']:2} "
              f"holdout={result['holdout_at_fit']:2} thr={result['threshold']:.3f} @0.5={result['total_at_half']:3} "
              f"sep={result['dev_separation']:+.3f}/{result['holdout_separation']:+.3f} {result['ms_per_comment']}ms/comment", flush=True)
        if len(names) <= 2:
            print("\n".join("    " + m for m in result["misses"]))
    print("\nRanked by dev accuracy (the selection metric):")
    for r in sorted(results, key=lambda r: (r["dev_at_fit"], r["dev_separation"]), reverse=True)[:10]:
        print(f"  {r['approach']:55} dev={r['dev_at_fit']:2}/{r['cases']['dev']} holdout={r['holdout_at_fit']:2}/{r['cases']['holdout']} total={r['total_at_fit']}")

if __name__ == "__main__":
    main(sys.argv[1:])
