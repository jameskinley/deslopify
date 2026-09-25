from .laya_provider import LayaProvider

class DecisionBox:

    def __init__(self, decisionProvider: LayaProvider):
        self._decisionProvider = decisionProvider

    def howUsefulIsThisComment(self, comment: str, context: str, target: int = 0, language: str = "python") -> float:
        """
        Scores how useful the comment is, from 0 to 1, based on the context provided.
        `target` is the line of `context` the comment sits above.
        """
        return self._decisionProvider.provide(comment, context, target, language)[0].usefulness
