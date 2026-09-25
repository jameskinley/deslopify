# Searches averages of already-run approaches, using the per-case scores in research/telemetry/experiments.jsonl.
# Run with: python -m research.ensembles [top_n] [max_size]
# Only runs against the current dataset are used; thresholds are fitted on dev only.
import json
import sys
from itertools import combinations

from .cases import load_cases
from .experiment import EXPERIMENTS_LOG, correct, dataset_hash, fit_threshold, separation

def latest_scores() -> dict[str, list[float]]:
    current = dataset_hash()
    scores = {}
    with open(EXPERIMENTS_LOG) as f:
        for line in f:
            record = json.loads(line)
            if record.get("dataset") == current and "scores" in record:
                scores[record["approach"]] = record["scores"]
    return scores

def main(top_n: int, max_size: int) -> None:
    cases = load_cases()
    scores = latest_scores()
    dev = [i for i, case in enumerate(cases) if case.split == "dev"]
    holdout = [i for i, case in enumerate(cases) if case.split == "holdout"]

    def evaluate(names: tuple[str, ...]) -> dict:
        averaged = [sum(scores[n][i] for n in names) / len(names) for i in range(len(cases))]
        dev_scored = [(cases[i], averaged[i]) for i in dev]
        threshold = fit_threshold(dev_scored)
        return {
            "members": names,
            "dev": correct(dev_scored, threshold),
            "holdout": correct([(cases[i], averaged[i]) for i in holdout], threshold),
            "threshold": threshold,
            "dev_separation": separation(dev_scored),
        }

    singles = sorted((evaluate((n,)) for n in scores), key=lambda r: (r["dev"], r["dev_separation"]), reverse=True)
    pool = [r["members"][0] for r in singles[:top_n]]
    results = [evaluate(combo) for size in range(2, max_size + 1) for combo in combinations(pool, size)]
    print(f"{len(scores)} approaches with scores; searched {len(results)} averages of the top {top_n} by dev\n")
    for r in sorted(results, key=lambda r: (r["dev"], r["dev_separation"]), reverse=True)[:15]:
        print(f"dev={r['dev']}/{len(dev)} holdout={r['holdout']}/{len(holdout)} total={r['dev'] + r['holdout']} "
              f"thr={r['threshold']:.3f} sep={r['dev_separation']:+.3f}  {' + '.join(r['members'])}")

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 12, int(sys.argv[2]) if len(sys.argv) > 2 else 3)
