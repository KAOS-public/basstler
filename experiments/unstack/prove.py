"""
Prove with step 3 the changes of one question that step 1 lets through.

Usage: ``python prove.py CLONE QUESTION KEPT NUMBER...``, where ``KEPT`` is ``alone`` or
``needed``, the smallest set found below. Prints one JSON object for each change;
``data/proofs.jsonl`` holds those of every run.
"""

from __future__ import annotations

import json
import sys
from enum import StrEnum
from pathlib import Path
from typing import Any

from cases import Question, RecordedCases

from basstler.git.commands import GitCommandRunner
from basstler.unstack.proof import Proof, ProofResult


class Kept(StrEnum):
    """
    Which pull requests below are kept under the change.
    """

    ALONE = "alone"
    """
    None.
    """

    NEEDED = "needed"
    """
    The smallest set steps 1 and 2 find.
    """


def said_by(*, result: ProofResult) -> dict[str, Any]:
    """
    :param result: What the checks and tests said.
    :return: It as one JSON object.
    """
    return {
        "proves": result.proves,
        "passes": result.passes,
        "failed_checks": result.failed_checks,
        "test_count": result.test_count,
        "failed_tests": result.failed_tests,
        "unstarted_suites": result.unstarted_suites,
        "changes_code": result.changes_code,
        "own_test_paths": [path.as_posix() for path in result.own_test_paths],
        "noticing_tests": result.noticing_tests,
    }


def main() -> None:
    """
    Prove the changes named on the command line, in the order they are named.
    """
    clone, question, kept, *numbers = sys.argv[1:]
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(clone)))
    by_number = {
        str(case.change.number): case
        for case in cases.of_question(question=Question(question))
    }
    for number in numbers:
        case = by_number[number]
        placement = cases.alone(case=case)
        if Kept(kept) is Kept.NEEDED:
            placement = cases.search(case=case).search(change=case.change).placement
        proof = Proof(
            git=cases.clone, base=placement.base, commit=placement.commit
        ).run()
        answer = {
            "question": question,
            "half": case.half,
            "number": case.change.number,
            "kept": [one.number for one in placement.kept],
        }
        print(json.dumps(answer | said_by(result=proof)), flush=True)


if __name__ == "__main__":
    main()
