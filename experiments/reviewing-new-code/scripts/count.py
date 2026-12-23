"""Counts the judgements and writes every number the README and the page state.

Usage: count.py DATA_DIRECTORY
"""

from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from basstler.text_file import TextFile

# %% settings fixed in the protocol
SEED = 20261223
"""The seed of the redraws."""

REDRAWS = 10_000
"""How often the pull requests of each project are drawn again."""

OWN_REPOSITORY = "KAOS-public/basstler"
"""The repository that is reported apart."""

JUDGEMENTS = {
    "subject": "aim behaviour exists place too_much tests name_text style question other".split(),
    "who": "program diff repository aim".split(),
    "result": "asked differently none unclear".split(),
    "sentence": ["yes", "no"],
}
"""The four judgements and their possible answers."""


# %% one comment
@dataclass(frozen=True)
class Comment:
    """A drawn comment with its first judgement."""

    repository_name: str
    """Owner and name of its project."""

    pull_request_number: int
    """The pull request it was made on."""

    in_test_code: bool
    """Whether its file is a test."""

    answers: dict[str, str]
    """The answer of each judgement."""

    @property
    def changed_the_code(self) -> bool:
        """:return: Whether the code changed because of it."""
        return self.answers["result"] in ("asked", "differently")


Condition = Callable[[Comment], bool]
"""Tells whether a comment counts."""


def read_answers(file: Path) -> dict[int, dict[str, str]]:
    """:return: The answers in a file of judgements, by the number of the comment."""
    with file.open(encoding="utf-8", newline="") as lines:
        return {int(row["index"]): row for row in csv.DictReader(lines)}


# %% shares
def share(projects: list[list[Comment]], counts: Condition, among: Condition) -> float:
    """:return: The mean over the projects of the share that counts; a project with no comment to count is left out."""
    shares = []
    for comments in projects:
        looked_at = [comment for comment in comments if among(comment)]
        if looked_at:
            shares.append(sum(map(counts, looked_at)) / len(looked_at))
    return sum(shares) / len(shares)


def redraw(comments: list[Comment], generator: random.Random) -> list[Comment]:
    """:return: The comments of as many pull requests, drawn again with repetition."""
    pull_requests: dict[int, list[Comment]] = defaultdict(list)
    for comment in comments:
        pull_requests[comment.pull_request_number].append(comment)
    groups = list(pull_requests.values())
    return [
        comment
        for group in generator.choices(groups, k=len(groups))
        for comment in group
    ]


def everything(comment: Comment) -> bool:
    """:return: Always true."""
    return True


def questions() -> dict[str, tuple[Condition, Condition]]:
    """:return: What is counted, and among which comments."""
    asked: dict[str, tuple[Condition, Condition]] = {}
    for judgement in ("subject", "who", "result", "sentence"):
        for answer in JUDGEMENTS[judgement]:
            asked[f"{judgement}: {answer}"] = (
                lambda comment, judgement=judgement, answer=answer: (
                    comment.answers[judgement] == answer
                ),
                everything,
            )
    changed = Comment.changed_the_code.fget
    asked["changed the code"] = (changed, everything)
    for subject in JUDGEMENTS["subject"]:
        asked[f"subject: {subject}, and it changed the code"] = (
            lambda comment, subject=subject: (
                comment.answers["subject"] == subject and comment.changed_the_code
            ),
            everything,
        )
    asked["in test code"] = (lambda comment: comment.in_test_code, everything)
    for answer in JUDGEMENTS["who"]:
        asked[f"changed the code, among who: {answer}"] = (
            changed,
            lambda comment, answer=answer: comment.answers["who"] == answer,
        )
        asked[f"who: {answer}, among those that changed the code"] = (
            lambda comment, answer=answer: comment.answers["who"] == answer,
            changed,
        )
    return asked


# %% agreement
def agreement(first: list[str], second: list[str]) -> dict[str, float]:
    """:return: The share of equal answers and Cohen's kappa."""
    size = len(first)
    equal = sum(one == other for one, other in zip(first, second, strict=True)) / size
    first_counts, second_counts = Counter(first), Counter(second)
    by_chance = (
        sum(first_counts[answer] * second_counts[answer] for answer in first_counts)
        / size**2
    )
    return {
        "comments": size,
        "equal": round(equal, 3),
        "kappa": round((equal - by_chance) / (1 - by_chance), 2),
    }


# %% command
def main() -> None:
    """Counts and writes ``results.json``."""
    data = Path(sys.argv[1])
    drawn = json.loads(TextFile(path=data / "drawn.json").read())["drawn"]
    first = read_answers(data / "first_judgement.csv")
    second = read_answers(data / "second_judgement.csv")
    for judged in (first, second):
        for index, row in judged.items():
            for judgement, possible in JUDGEMENTS.items():
                if row[judgement] not in possible:
                    raise ValueError(
                        f"comment {index}: {judgement} is {row[judgement]!r}"
                    )
    by_project: dict[str, list[Comment]] = defaultdict(list)
    for place in drawn:
        by_project[place["repository"]].append(
            Comment(
                place["repository"],
                place["number"],
                "test" in place["path"],
                first[place["index"]],
            )
        )
    own = by_project.pop(OWN_REPOSITORY)
    projects = [by_project[name] for name in sorted(by_project)]
    generator = random.Random(SEED)
    redraws = [
        [redraw(comments, generator) for comments in projects] for _ in range(REDRAWS)
    ]
    results: dict = {"eight projects": {}, "this repository": {}, "agreement": {}}
    for name, (counts, among) in questions().items():
        values = sorted(share(again, counts, among) for again in redraws)
        everyone = [
            comment for comments in projects for comment in comments if among(comment)
        ]
        results["eight projects"][name] = {
            "percent": round(100 * share(projects, counts, among), 1),
            "from": round(100 * values[int(0.025 * REDRAWS)], 1),
            "to": round(100 * values[int(0.975 * REDRAWS)], 1),
            "count": sum(map(counts, everyone)),
            "of": len(everyone),
        }
        looked_at = [comment for comment in own if among(comment)]
        results["this repository"][name] = {
            "count": sum(map(counts, looked_at)),
            "of": len(looked_at),
        }
    results["subject by who, eight projects"] = {
        subject: Counter(
            comment.answers["who"]
            for comments in projects
            for comment in comments
            if comment.answers["subject"] == subject
        )
        for subject in JUDGEMENTS["subject"]
    }
    results["changed by subject, eight projects"] = {
        subject: [
            sum(
                comment.changed_the_code
                for comments in projects
                for comment in comments
                if comment.answers["subject"] == subject
            ),
            sum(
                comment.answers["subject"] == subject
                for comments in projects
                for comment in comments
            ),
        ]
        for subject in JUDGEMENTS["subject"]
    }
    for judgement in JUDGEMENTS:
        results["agreement"][judgement] = agreement(
            [first[index][judgement] for index in second],
            [second[index][judgement] for index in second],
        )
    TextFile(path=data / "results.json").write(
        text=json.dumps(results, indent=1) + "\n"
    )


if __name__ == "__main__":
    main()
