from laya import Router
from pydantic import BaseModel

ALLOW_COMMENT_QUESTION = {
    "type": "choice",
    "instructions": "Does this comment tell the reader something the code does not already say?",
    "criteria": {
        "A": "explains why, a constraint, a side effect or outside context that the code itself does not show",
        "B": "restates what the code already says, or describes a change that was made"
    }
}
USEFUL_OPTION = "A"

class LayaOutcome(BaseModel):
    usefulness: float

class LayaProvider:

    def __init__(self):
        self._router = Router()
        self._questions = {"allow_comment": ALLOW_COMMENT_QUESTION}

    def provide(self, state: str) -> list[LayaOutcome]:
        answers = self._router.predict(state, self._questions, model="english")["answers"]

        return [LayaOutcome(usefulness=answers["allow_comment"]["probabilities"][USEFUL_OPTION])]
