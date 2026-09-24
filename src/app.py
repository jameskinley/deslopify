# POC for Jev / Laya type models.
from .laya_provider import LayaProvider
from .decision_box import DecisionBox
from .cases import load_cases

box = DecisionBox(decisionProvider=LayaProvider())

USEFUL_THRESHOLD = 0.5

CASES = load_cases()

failures = []
for case in CASES:
    usefulness = box.howUsefulIsThisComment(case["comment"], case["code"])
    print(f"{usefulness:.2f}  expected useful={case['useful']}  {case['comment']}")
    if (usefulness > USEFUL_THRESHOLD) != case["useful"]:
        failures.append(f"  {usefulness:.2f}  expected useful={case['useful']}  {case['comment']}")

assert not failures, f"{len(failures)}/{len(CASES)} wrong:\n" + "\n".join(failures)
