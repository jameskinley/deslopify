import json
from pathlib import Path

DATASET = Path(__file__).parent.parent / "data" / "comments.json"

def load_cases(path: Path = DATASET) -> list[dict]:
    with open(path) as f:
        return [{**case, "code": "\n".join(case["code"])} for case in json.load(f)]
