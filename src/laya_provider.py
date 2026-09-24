import time

from laya import Router
from pydantic import BaseModel

from .approaches import CURRENT, QUESTIONS, Approach
from .telemetry import Telemetry

class LayaOutcome(BaseModel):
    usefulness: float
    reason: str | None = None

class LayaProvider:

    def __init__(self, approach: Approach = CURRENT, router: Router | None = None, telemetry: Telemetry | None = None):
        self._approach = approach
        self._question = QUESTIONS[approach.question]
        self.telemetry = telemetry or Telemetry()
        self._router = router or Router(hooks=[self.telemetry])
        if approach.model not in self.telemetry.load_ms:
            started = time.perf_counter()
            self._router.load(approach.model)
            self.telemetry.load_ms[approach.model] = round((time.perf_counter() - started) * 1000, 1)

    def provide(self, comment: str, code: str, target: int = 0, language: str = "python") -> list[LayaOutcome]:
        state = self._approach.state(comment, code.split("\n"), target, language)
        answers = self._router.predict(state, self._question.questions, model=self._approach.model)["answers"]

        return [LayaOutcome(usefulness=self._question.usefulness(answers), reason=self._question.reason(answers))]
