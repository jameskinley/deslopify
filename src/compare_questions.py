# Scores question variants against data/comments.json. Run with: python -m src.compare_questions
from laya import Router
from laya.common import build_sequence
from .cases import load_cases
from .decision_box import commentState
from .laya_provider import ALLOW_COMMENT_QUESTION, USEFUL_OPTION

USEFUL_THRESHOLD = 0.5

def swapped(question: dict) -> dict:
    a, b = question["criteria"]
    return {**question, "criteria": {a: question["criteria"][b], b: question["criteria"][a]}}

VARIANTS = {
    "current": (ALLOW_COMMENT_QUESTION, USEFUL_OPTION),
    "current_swapped": (swapped(ALLOW_COMMENT_QUESTION), "B"),
}

router = Router()
agent = router.load("english")
cases = load_cases()

def overflow(question: dict, state: str) -> int:
    prefix, _ = build_sequence(agent.tok, "", {"t": question["type"], "ins": question["instructions"], "crit": question["criteria"]},
                               agent.cfg["max_len"], agent.cfg["head_max_len"])
    return len(agent.tok(state, add_special_tokens=False)["input_ids"]) - (agent.cfg["max_len"] - len(prefix))

for case in cases:
    over = overflow(ALLOW_COMMENT_QUESTION, commentState(case["comment"], case["code"]))
    if over > 0:
        print(f"TRUNCATED by {over} tokens: {case['comment']}")

for name, (question, useful_option) in VARIANTS.items():
    useful_p, redundant_p, misses = [], [], []
    for case in cases:
        answer = router.predict(commentState(case["comment"], case["code"]), {"q": question}, model="english")["answers"]["q"]
        p_useful = answer["probabilities"][useful_option]
        (useful_p if case["useful"] else redundant_p).append(p_useful)
        if (p_useful > USEFUL_THRESHOLD) != case["useful"]:
            misses.append(f"  {p_useful:.2f}  expected useful={case['useful']}  {case['comment']}")
    separation = sum(useful_p) / len(useful_p) - sum(redundant_p) / len(redundant_p)
    print(f"\n{name}: {len(cases) - len(misses)}/{len(cases)} correct, separation={separation:+.3f}")
    print("\n".join(misses))
