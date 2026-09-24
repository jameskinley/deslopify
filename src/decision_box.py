from .laya_provider import LayaProvider

def commentState(comment: str, context: str) -> str:
    return f"Comment: {comment}\nContext: {context}"

class DecisionBox:

    def __init__(self, decisionProvider: LayaProvider):
        self._decisionProvider = decisionProvider

    def howUsefulIsThisComment(self, comment: str, context: str) -> float:
        """
        Scores how useful the comment is, from 0 to 1, based on the context provided.
        """
        return self._decisionProvider.provide(commentState(comment, context))[0].usefulness
