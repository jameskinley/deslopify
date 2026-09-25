import warnings
from dataclasses import dataclass
from typing import Callable

from laya import Router

from .domain import Comment
from .telemetry import Telemetry


def comment_only(comment: Comment, source: str) -> dict:
    return {"comment": comment.text, "code": "", "language": comment.language}


@dataclass(frozen=True)
class LayaPrompt:
    model: str
    question: dict
    useful_option: str
    threshold: float
    state: Callable[[Comment, str], str | dict] = comment_only


DEFAULT_PROMPT = LayaPrompt(
    model="typed-decisions",
    question={
        "type": "choice",
        "instructions": "Does this comment tell the reader something the code does not already say?",
        "criteria": {
            "A": "explains why, a constraint, a side effect or outside context that the code itself does not show",
            "B": "only repeats what the code already says in words, or is a note about an edit, or says nothing",
        },
    },
    useful_option="A",
    threshold=0.5,
)


class LayaJudge:
    def __init__(self, prompt: LayaPrompt = DEFAULT_PROMPT, router: Router | None = None, telemetry: Telemetry | None = None):
        self._prompt = prompt
        self.telemetry = telemetry or Telemetry()
        self._router = router or Router(hooks=[self.telemetry])
        self.description = f"model {prompt.model}"
        self.threshold = prompt.threshold

    def load(self) -> None:
        with warnings.catch_warnings():
            # Laya warns about temperatures for 11+ option questions; ours has two.
            warnings.filterwarnings("ignore", message="laya: this checkpoint ships invalid temperatures", category=RuntimeWarning)
            self.telemetry.timed_load(self._prompt.model, self._router.load)

    def usefulness(self, comment: Comment, source: str) -> float:
        self.load()
        state = self._prompt.state(comment, source)
        answers = self._router.predict(state, {"q": self._prompt.question}, model=self._prompt.model)["answers"]
        return answers["q"]["probabilities"][self._prompt.useful_option]
