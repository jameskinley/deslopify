import json
from dataclasses import dataclass
from pathlib import Path

DATASET = Path(__file__).parent.parent / "data" / "comments.json"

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
