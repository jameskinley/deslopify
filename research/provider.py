import time

from dataclasses import dataclass

from deslopify.telemetry import Telemetry
from laya import Router

from .approaches import CURRENT, QUESTIONS, Approach, Ensemble

@dataclass(frozen=True)
class LayaOutcome:
    usefulness: float
    reason: str | None = None

class LayaProvider:

    def __init__(self, approach: Approach | Ensemble = CURRENT, router: Router | None = None, telemetry: Telemetry | None = None):
        self._members = approach.members if isinstance(approach, Ensemble) else (approach,)
        self.telemetry = telemetry or Telemetry()
        self._router = router or Router(hooks=[self.telemetry])
        for model in {member.model for member in self._members} - set(self.telemetry.load_ms):
            started = time.perf_counter()
            self._router.load(model)
            self.telemetry.load_ms[model] = round((time.perf_counter() - started) * 1000, 1)

    def provide(self, comment: str, code: str, target: int = 0, language: str = "python") -> list[LayaOutcome]:
        usefulness, reason = [], None
        for member in self._members:
            question = QUESTIONS[member.question]
            state = member.state(comment, code.split("\n"), target, language)
            answers = self._router.predict(state, question.questions, model=member.model)["answers"]
            usefulness.append(question.usefulness(answers))
            reason = reason or question.reason(answers)

        return [LayaOutcome(usefulness=sum(usefulness) / len(usefulness), reason=reason)]
