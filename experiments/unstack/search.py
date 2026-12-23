"""
Ask with steps 1 and 2 which pull requests below each stacked one it needs.

Usage: ``python search.py CLONE QUESTION HALF [PART PARTS]``. Prints one JSON object for
each stacked pull request; ``data/needs.jsonl`` holds those of both questions and
halves.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from cases import Case, Half, Question, RecordedCases

from basstler.git.commands import GitCommandRunner
from basstler.unstack.named_needs import NamedNeed, NamedNeedSearch
from basstler.unstack.placement import Placement


def obstacles_of(*, placement: Placement) -> dict[str, Any]:
    """
    :param placement: A try.
    :return: What is in its way.
    """
    conflict = placement.conflict
    if conflict is None:
        return {"missing": [str(lack.use) for lack in placement.missing]}
    return {
        "conflict_of": conflict.change.number,
        "conflicting_paths": [path.as_posix() for path in conflict.paths],
    }


def said_by(*, need: NamedNeed) -> dict[str, Any]:
    """
    :param need: A need by name.
    :return: It as one JSON object.
    """
    return {
        "number": need.change.number,
        "changed_paths": [path.as_posix() for path in need.changed_paths],
        "uses": [str(lack.use) for lack in need.uses],
    }


def answer_for(
    *, cases: RecordedCases, case: Case, question: Question
) -> dict[str, Any]:
    """
    :param cases: The recorded cases.
    :param case: One of them.
    :param question: Where it is put.
    :return: What steps 1 and 2 say about it.
    """
    change = case.change
    needed = cases.search(case=case).search(change=change)
    answer = {
        "question": question,
        "half": case.half,
        "number": change.number,
        "lines": change.own_change.line_count,
        "below": [one.number for one in change.below],
        "stands_alone": needed.stands_alone,
        "alone": obstacles_of(placement=needed.alone),
        "stands_on_the_one_below": needed.alone.keeping(kept=change.below[-1:]).stands,
        "needed": [one.number for one in needed.placement.kept],
        "collides": needed.collides,
        "left": obstacles_of(placement=needed.placement),
    }
    if question is Question.START:
        answer["needed_by_name"] = [
            said_by(need=need)
            for need in NamedNeedSearch(change=change, reader=cases.reader).needs
        ]
    return answer


def main() -> None:
    """
    Answer for one question and one half, or for every so many of them.
    """
    clone, question, half, *share = sys.argv[1:]
    part, parts = (int(word) for word in share) if share else (0, 1)
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(clone)))
    of_half = [
        case
        for case in cases.of_question(question=Question(question))
        if case.half is Half(half)
    ]
    for case in of_half[part::parts]:
        answer = answer_for(cases=cases, case=case, question=Question(question))
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
