from dataclasses import dataclass
from itertools import product
from typing import Callable

COMMENT_PREFIX = {"python": "#", "javascript": "//", "go": "//", "sql": "--"}

def trim(lines: list[str], target: int, radius: int | None) -> tuple[list[str], int]:
    if radius is None:
        return lines, target
    if radius < 0:
        return [], 0
    start = max(0, target - radius)
    return lines[start:target + radius + 1], target - start

def labelled(comment: str, lines: list[str], target: int, language: str) -> str:
    return f"Comment: {comment}\nContext: " + "\n".join(lines)

def inline(comment: str, lines: list[str], target: int, language: str) -> str:
    if not lines:
        return f"{COMMENT_PREFIX[language]} {comment}"
    line = lines[target]
    indent = line[:len(line) - len(line.lstrip())]
    return "\n".join([*lines[:target], f"{indent}{COMMENT_PREFIX[language]} {comment}", *lines[target:]])

def as_json(comment: str, lines: list[str], target: int, language: str) -> dict:
    return {"comment": comment, "code": "\n".join(lines), "language": language}

FORMATS = {"labelled": labelled, "inline": inline, "json": as_json}
WINDOWS = {"full": None, "pm2": 2, "pm1": 1, "line": 0, "none": -1}
MODELS = ["english", "typed-decisions", "multilingual"]

INSTRUCTIONS = "Does this comment tell the reader something the code does not already say?"
INFORMATIVE = "explains why, a constraint, a side effect or outside context that the code itself does not show"
REDUNDANT = "restates what the code already says, or describes a change that was made"

CATEGORIES = {
    "A": ("useful", "explains why the code is written this way"),
    "B": ("useful", "warns about a constraint, precondition or side effect"),
    "C": ("useful", "gives a fact from outside the code, such as units, formats or an external rule"),
    "D": ("useful", "explains code that is hard to read"),
    "E": ("restates the code", "restates what the code already says"),
    "F": ("narrates a change", "describes a change that was made to the code"),
    "G": ("says nothing", "is a placeholder or says nothing, like a vague TODO"),
}

@dataclass(frozen=True)
class Question:
    questions: dict
    usefulness: Callable[[dict], float]
    reason: Callable[[dict], str | None] = lambda answers: None

def _removal_reason(answers: dict) -> str:
    probabilities = answers["q"]["probabilities"]
    key = max((k for k, (kind, _) in CATEGORIES.items() if kind != "useful"), key=probabilities.get)
    return CATEGORIES[key][0]

QUESTIONS = {
    "choice_ab": Question(
        {"q": {"type": "choice", "instructions": INSTRUCTIONS, "criteria": {"A": INFORMATIVE, "B": REDUNDANT}}},
        lambda a: a["q"]["probabilities"]["A"],
    ),
    "choice_ba": Question(
        {"q": {"type": "choice", "instructions": INSTRUCTIONS, "criteria": {"A": REDUNDANT, "B": INFORMATIVE}}},
        lambda a: a["q"]["probabilities"]["B"],
    ),
    "choice_ab_examples": Question(
        {"q": {"type": "choice", "instructions": INSTRUCTIONS, "criteria": {
            "A": INFORMATIVE + ", like 'the vendor API is 1-indexed' or 'must run after auth'",
            "B": REDUNDANT + ", like 'loop over the list' or 'changed this to a dict'"}}},
        lambda a: a["q"]["probabilities"]["A"],
    ),
    "choice_ab_delete": Question(
        {"q": {"type": "choice", "instructions": "If this comment were deleted, would a developer reading the code lose anything?",
               "criteria": {"A": "yes: it says why, or gives a constraint, side effect or fact the code cannot show",
                            "B": "no: the code already says it, or it only describes an edit"}}},
        lambda a: a["q"]["probabilities"]["A"],
    ),
    "choice_abc": Question(
        {"q": {"type": "choice", "instructions": INSTRUCTIONS, "criteria": {
            "A": INFORMATIVE,
            "B": "restates what the code already says",
            "C": "describes a change that was made to the code"}}},
        lambda a: a["q"]["probabilities"]["A"],
        lambda a: {"B": "restates the code", "C": "narrates a change"}[max("BC", key=a["q"]["probabilities"].get)],
    ),
    "reviewer": Question(
        {"q": {"type": "choice", "instructions": "What should the code reviewer do with this comment?", "criteria": {
            "keep": "Keep the comment: it tells the reader why, or gives a constraint, side effect or outside fact the code cannot show.",
            "remove": "Remove the comment: it only restates what the code does, or describes an edit that was made."}}},
        lambda a: a["q"]["probabilities"]["keep"],
    ),
    "reviewer_reasons": Question(
        {"q": {"type": "choice", "instructions": "What should the code reviewer do with this comment?", "criteria": {
            "keep": "Keep the comment: it tells the reader why, or gives a constraint, side effect or outside fact the code cannot show.",
            "remove_restates": "Remove the comment: it only restates what the code does.",
            "remove_history": "Remove the comment: it describes an edit that was made, which belongs in version control.",
            "remove_empty": "Remove the comment: it is a placeholder or says nothing."}}},
        lambda a: a["q"]["probabilities"]["keep"],
        lambda a: max(("remove_restates", "remove_history", "remove_empty"), key=a["q"]["probabilities"].get),
    ),
    "reviewer_noul": Question(
        {"q": {"type": "noul", "instructions": "This comment tells the reader something the code does not already say.", "criteria": {
            "true": "The comment explains why, or gives a constraint, side effect or outside fact the code cannot show.",
            "false": "The comment only restates what the code does, or describes an edit that was made."}}},
        lambda a: a["q"]["noul"],
    ),
    "noul": Question(
        {"q": {"type": "noul", "instructions": INSTRUCTIONS, "criteria": {"true": INFORMATIVE, "false": REDUNDANT}}},
        lambda a: a["q"]["noul"],
    ),
    "noul_ab": Question(
        {"q": {"type": "noul", "instructions": INSTRUCTIONS, "criteria": {"true": INFORMATIVE, "false": REDUNDANT},
               "labels": {"true": "A", "false": "B"}}},
        lambda a: a["q"]["noul"],
    ),
    "score": Question(
        {"q": {"type": "score", "instructions": "How much does this comment tell the reader that the code does not already say?",
               "criteria": [REDUNDANT, "adds a little that the code does not already say", INFORMATIVE]}},
        lambda a: a["q"]["score"] / 2,
    ),
    "categories": Question(
        {"q": {"type": "choice", "instructions": "What does this comment do?",
               "criteria": {key: description for key, (_, description) in CATEGORIES.items()}}},
        lambda a: sum(p for k, p in a["q"]["probabilities"].items() if CATEGORIES[k][0] == "useful"),
        _removal_reason,
    ),
    "ensemble": Question(
        {"adds": {"type": "choice", "instructions": INSTRUCTIONS, "criteria": {"A": INFORMATIVE, "B": REDUNDANT}},
         "restates": {"type": "choice", "instructions": "Does this comment only repeat what the code does?",
                      "criteria": {"A": "yes, it only repeats the code", "B": "no, it adds something the code does not say"}}},
        lambda a: (a["adds"]["probabilities"]["A"] + a["restates"]["probabilities"]["B"]) / 2,
    ),
}

@dataclass(frozen=True)
class Approach:
    model: str
    question: str
    format: str
    window: str

    @property
    def name(self) -> str:
        return f"{self.model}/{self.question}/{self.format}/{self.window}"

    def state(self, comment: str, lines: list[str], target: int, language: str) -> str | dict:
        lines, target = trim(lines, target, WINDOWS[self.window])
        return FORMATS[self.format](comment, lines, target, language)

AB_INSTRUCTIONS = {
    "i0": INSTRUCTIONS,
    "i1": "Does this comment add information that a reader could not get from the code alone?",
    "i2": "Is this comment worth keeping in the code?",
}
AB_USEFUL = {
    "a0": INFORMATIVE,
    "a1": "adds information the code cannot show: a reason, a warning, a constraint, a hidden dependency or a fact about something outside the code",
    "a2": "explains why the code is like this, or warns the reader about something they could get wrong",
}
AB_REDUNDANT = {
    "b0": REDUNDANT,
    "b1": "only repeats what the code already says in words, or is a note about an edit, or says nothing",
    "b2": "adds nothing: a reader of the code alone would already know it",
}
for (i, instructions), (u, useful), (r, redundant) in product(AB_INSTRUCTIONS.items(), AB_USEFUL.items(), AB_REDUNDANT.items()):
    QUESTIONS[f"ab-{i}{u}{r}"] = Question(
        {"q": {"type": "choice", "instructions": instructions, "criteria": {"A": useful, "B": redundant}}},
        lambda a: a["q"]["probabilities"]["A"],
    )

@dataclass(frozen=True)
class Ensemble:
    members: tuple[Approach, ...]

    @property
    def name(self) -> str:
        return " + ".join(member.name for member in self.members)

APPROACHES = {a.name: a for a in (Approach(*combo) for combo in product(MODELS, QUESTIONS, FORMATS, WINDOWS))}

COMMENT_ONLY = APPROACHES["typed-decisions/ab-i0a0b1/json/none"]
CODE_AWARE = [APPROACHES[name] for name in (
    "typed-decisions/choice_ab_delete/labelled/line",
    "typed-decisions/choice_ab/labelled/pm2",
    "typed-decisions/choice_ab/labelled/full",
    "typed-decisions/ab-i0a0b1/json/line",
    "typed-decisions/ab-i0a0b1/json/pm2",
    "english/choice_ab/labelled/pm2",
)]
for ensemble in (Ensemble((COMMENT_ONLY, member)) for member in CODE_AWARE):
    APPROACHES[ensemble.name] = ensemble

CURRENT = COMMENT_ONLY
