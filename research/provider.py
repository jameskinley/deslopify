from deslopify.domain import Comment
from deslopify.telemetry import Telemetry
from laya import Router

from .approaches import QUESTIONS, Approach, Ensemble


class ResearchJudge:
    """A CommentJudge for any research approach, so the grid is scored the same way as the shipped prompt."""

    def __init__(self, approach: Approach | Ensemble, router: Router, telemetry: Telemetry):
        self._members = approach.members if isinstance(approach, Ensemble) else (approach,)
        self._router = router
        self.description = approach.name
        self.threshold = 0.5
        for model in {member.model for member in self._members}:
            telemetry.timed_load(model, router.load)

    def usefulness(self, comment: Comment, source: str) -> float:
        scores = []
        for member in self._members:
            question = QUESTIONS[member.question]
            state = member.state(comment.text, source.split("\n"), comment.target_line - 1, comment.language)
            answers = self._router.predict(state, question.questions, model=member.model)["answers"]
            scores.append(question.usefulness(answers))
        return sum(scores) / len(scores)
