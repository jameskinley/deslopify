# POC for Jev / Laya type models.
from .laya_provider import LayaProvider
from .decision_box import DecisionBox
from .cases import load_cases
from .telemetry import TELEMETRY_DIR, Telemetry

provider = LayaProvider(telemetry=Telemetry(log_path=TELEMETRY_DIR / "predictions.jsonl"))
box = DecisionBox(decisionProvider=provider)

USEFUL_THRESHOLD = 0.5
TARGET_CORRECT = 90

CASES = load_cases()

failures = []
for case in CASES:
    usefulness = box.howUsefulIsThisComment(case.comment, "\n".join(case.code), case.target, case.language)
    print(f"{usefulness:.2f}  expected useful={case.useful}  {case.comment}")
    if (usefulness > USEFUL_THRESHOLD) != case.useful:
        failures.append(f"  {usefulness:.2f}  expected useful={case.useful}  {case.comment}")

print(provider.telemetry.summary())

correct = len(CASES) - len(failures)
print(f"{correct}/{len(CASES)} correct, target {TARGET_CORRECT}")

assert correct >= TARGET_CORRECT, f"{len(failures)}/{len(CASES)} wrong:\n" + "\n".join(failures)
