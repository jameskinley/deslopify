import pytest

from deslopify.laya_judge import LayaJudge
from research.cases import DATA, as_comment, load_cases


@pytest.fixture(scope="module")
def judge():
    return LayaJudge()


@pytest.mark.model
@pytest.mark.parametrize("dataset, minimum", [("comments.json", 90), ("java.json", 18)])
def test_default_prompt_meets_its_target(judge, dataset, minimum):
    cases = load_cases(DATA / dataset)
    misses = [case.comment for case in cases if (judge.usefulness(*as_comment(case)) > judge.threshold) != case.useful]

    assert len(cases) - len(misses) >= minimum, misses
