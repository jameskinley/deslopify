import json
from dataclasses import dataclass
from pathlib import Path

from deslopify.domain import Comment

DATA = Path(__file__).parent / "data"
DATASET = DATA / "comments.json"

@dataclass(frozen=True)
class Case:
    useful: bool
    comment: str
    code: tuple[str, ...]
    note: str = ""
    target: int = 0
    language: str = "python"
    split: str = "dev"

def load_cases(path: Path = DATASET) -> list[Case]:
    with open(path) as f:
        return [Case(**{**case, "code": tuple(case["code"])}) for case in json.load(f)]

def as_comment(case: Case) -> tuple[Comment, str]:
    line = case.target + 1
    comment = Comment(path=case.comment, language=case.language, text=case.comment, start_line=line,
                      end_line=line, target_line=line, trailing=False, span=(0, 0))
    return comment, "\n".join(case.code)
